import threading
import unittest
from unittest.mock import MagicMock, patch

import discovery
from common import PeerManager


class DiscoveryTests(unittest.TestCase):
    def test_live_change_and_retry_after_send_error(self):
        old = discovery.DiscoveryRoute("10.69.0.2", "10.69.255.255")
        new = discovery.DiscoveryRoute("192.168.43.2", "192.168.43.255")
        retried = threading.Event()
        sent_on_new = threading.Event()
        attempts = []

        def send(message, route, automatic):
            attempts.append(route)
            if len(attempts) == 1:
                raise OSError("address no longer available")
            if route == old:
                retried.set()
            if route == new:
                sent_on_new.set()

        stop = threading.Event()
        with (
            patch.object(discovery, "UDP_PORT", 0),
            patch.object(discovery, "BROADCAST_INTERVAL", 0.05),
            patch.object(discovery, "select_route", return_value=old) as select,
            patch.object(discovery, "_send_presence", side_effect=send),
            patch.object(discovery, "safe_print"),
        ):
            workers = discovery.start_discovery("Ten", 5001, PeerManager(), stop)
            try:
                self.assertTrue(retried.wait(2), "sender stopped after an OSError")
                select.return_value = new
                self.assertTrue(sent_on_new.wait(2), "sender kept the old route")
            finally:
                stop.set()
                for worker in workers:
                    worker.join(2)
            self.assertTrue(all(not worker.is_alive() for worker in workers))

    def test_auto_tries_limited_broadcast_when_directed_send_fails(self):
        route = discovery.DiscoveryRoute("10.69.0.2", "10.69.255.255")
        sock = MagicMock()
        sock.sendto.side_effect = [OSError("route unavailable"), 6]
        with patch.object(discovery, "_make_udp_socket") as make:
            make.return_value.__enter__.return_value = sock
            discovery._send_presence(b"sample", route, automatic=True)
        sock.bind.assert_called_once_with((route.source, 0))
        targets = [call.args[1][0] for call in sock.sendto.call_args_list]
        self.assertEqual(targets, [route.destination, "255.255.255.255"])

    def test_android_hotspot_mask_and_restricted_interface_lookup(self):
        output = (
            "3: rmnet0 inet 100.64.3.4/24 brd 100.64.3.255 scope global rmnet0\n"
            "5: ap0 inet 10.69.247.2/20 brd 10.69.255.255 scope global ap0\n"
        )
        with (
            patch.object(discovery.sys, "platform", "android"),
            patch.object(discovery.shutil, "which", return_value="ip"),
            patch.object(discovery.subprocess, "check_output", return_value=output) as cmd,
        ):
            self.assertEqual(discovery.select_route(), ("10.69.247.2", "10.69.255.255"))
            cmd.side_effect = OSError("permission denied")
            self.assertEqual(discovery.select_route(), (None, "255.255.255.255"))
