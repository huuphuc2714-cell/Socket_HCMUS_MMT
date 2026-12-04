import ipaddress
import re
import socket
import subprocess
import threading
import time

from common import (
    UDP_PORT, BROADCAST_INTERVAL, UDP_HELLO, UDP_BYE, PeerManager, safe_print
)

def _make_udp_socket() -> socket.socket:
    """Tạo UDP socket có SO_REUSEADDR (và SO_REUSEPORT nếu hệ điều hành hỗ trợ)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR,1)

    if hasattr(socket, "SO_REUSEPORT"):
        try:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    return sock

def _get_lan_ip() -> str | None:
    """Hỏi hệ điều hành địa chỉ nguồn của tuyến IPv4 đang dùng."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return probe.getsockname()[0]
    except OSError:
        return None


def get_default_broadcast() -> str:
    lan_ip = _get_lan_ip()
    if lan_ip:
        try:
            output = subprocess.check_output(
                ["ipconfig"], text=True, errors="replace", timeout=5
            )
            lines = output.splitlines()
            for address_line, mask_line in zip(lines, lines[1:]):
                # ipconfig đặt subnet mask ngay sau IPv4 của cùng adapter.
                address = address_line.partition(":")[2].strip().split("(")[0].strip()
                if address != lan_ip:
                    continue
                mask = mask_line.partition(":")[2].strip()
                if re.fullmatch(r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}", mask):
                    network = ipaddress.IPv4Interface(f"{lan_ip}/{mask}").network
                    if network.prefixlen < 31:
                        return str(network.broadcast_address)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return "255.255.255.255"


def _bind_sender(sock: socket.socket, destination: str):
    if destination.startswith("127."):
        return
    lan_ip = _get_lan_ip()
    if lan_ip:
        try:
            sock.bind((lan_ip, 0))
        except OSError as error:
            safe_print(f"[UDP] Không bind được IP {lan_ip}, dùng tuyến mặc định: {error}")


def _announcer(username: str, tcp_port: int, status_ref: list, stop_event: threading.Event, broadcast_addr: str | None = None):
    """Định kỳ broadcast HELLO|<name>|
    <tcp_port>|<status>."""
    if broadcast_addr is None:
        broadcast_addr = get_default_broadcast()
    with _make_udp_socket() as sock:
        _bind_sender(sock, broadcast_addr)
        while not stop_event.is_set():
            msg = f"{UDP_HELLO}|{username}|{tcp_port}|{status_ref[0]}"
            try:
                sock.sendto(msg.encode("utf-8"), (broadcast_addr, UDP_PORT))
            except OSError as error:
                safe_print(f"Gửi HELLO thất bại: {error}")
            stop_event.wait(BROADCAST_INTERVAL)

def _listener(sock: socket.socket, my_username: str, peer_manager: PeerManager, stop_event: threading.Event, notify):
    """Lắng nghe gói UDP; cập nhật peer_manager; thông báo khi có peer mới/mất."""
    with sock:
        next_cleanup = time.monotonic()
        while not stop_event.is_set():
            if time.monotonic() >= next_cleanup:
                for name in peer_manager.remove_expired_peers():
                    notify("offline", name)
                next_cleanup = time.monotonic() + 0.5
            try:
                data, addr = sock.recvfrom(65535)
                parts = data.decode("utf-8").split("|")
            except (socket.timeout, UnicodeDecodeError):
                continue

            if len(parts) < 2 or not parts[1] or parts[1] == my_username:
                continue

            name = parts[1]

            if parts[0] == UDP_BYE and len(parts) == 2:
                if peer_manager.remove_peer(name):
                    notify("offline", name)
                continue

            if parts[0] != UDP_HELLO or len(parts) != 4:
                continue

            try:
                port = int(parts[2])
            except ValueError:
                continue

            status = parts[3]
            if not 1 <= port <= 65535 or status not in ("online", "away"):
                continue

            is_new = peer_manager.get_peer(name) is None
            peer_manager.update_peer(name, addr[0], port, status)
            if is_new:
                notify("online", name)

def start_discovery(
    username: str,
    tcp_port: int,
    peer_manager: PeerManager,
    stop_event: threading.Event,
    status_ref: list = None,
    broadcast_addr: str | None = None,
    on_peer_event=None,
):
    """
    Khởi chạy các luồng UDP:
    1. Announcer: định kỳ broadcast HELLO kèm username, tcp_port, status.
    2. Listener: lắng nghe gói UDP, cập nhật peer_manager, in thông báo.

    Args:
        status_ref: list 1 phần tử ['online'|'away'] — dùng chung để cập nhật status.
        broadcast_addr: địa chỉ broadcast (dùng '127.255.255.255' khi test 1 máy).
        on_peer_event: callback(event: str, peer_name: str) khi peer online/offline.
    """
    if status_ref is None:
        status_ref = ["online"]

    def notify(event, name):
        if on_peer_event is not None:
            on_peer_event(event, name)
            return

        peer = peer_manager.get_peer(name)
        if event == "online" and peer is not None:
            safe_print(f"[{username}] {name} {peer.ip}:{peer.tcp_port} ({peer.status})")
        else:
            safe_print(f"[{username}] {name} {event}")

    receiver = _make_udp_socket()
    try:
        receiver.bind(("", UDP_PORT))
        receiver.settimeout(0.5)
    except OSError:
        receiver.close()
        raise

    workers = [
        threading.Thread(
            target=_listener,
            args=(receiver, username, peer_manager, stop_event, notify),
            daemon=True,
        ),
        threading.Thread(
            target=_announcer,
            args=(username, tcp_port, status_ref, stop_event, broadcast_addr),
            daemon=True,
        ),
    ]

    for worker in workers:
        worker.start()

    return workers

def send_bye(username: str, broadcast_addr: str | None = None):
    """Gửi gói tin UDP BYE báo thoát chương trình."""
    if broadcast_addr is None:
        broadcast_addr = get_default_broadcast()
    with _make_udp_socket() as sock:
        _bind_sender(sock, broadcast_addr)
        message = f"{UDP_BYE}|{username}"
        sock.sendto(message.encode("utf-8"), (broadcast_addr, UDP_PORT))
