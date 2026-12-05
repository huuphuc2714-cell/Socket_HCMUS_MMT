import ipaddress
import shutil
import socket
import subprocess
import sys
import threading
import time
from typing import NamedTuple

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

class DiscoveryRoute(NamedTuple):
    source: str | None
    destination: str


LIMITED_BROADCAST = "255.255.255.255"


def _linux_lan_interfaces():
    """Đọc Wi-Fi/hotspot trên Linux hoặc Android khi lệnh ip được phép chạy."""
    ip = shutil.which("ip")
    if not ip:
        return []
    try:
        output = subprocess.check_output(
            [ip, "-o", "-4", "addr", "show", "up"], text=True,
            stderr=subprocess.DEVNULL, timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    interfaces = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 4 or fields[2] != "inet" or "brd" not in fields:
            continue
        try:
            iface = ipaddress.IPv4Interface(fields[3])
        except ValueError:
            continue
        if iface.network.prefixlen < 31:
            name = fields[1].split("@", 1)[0]
            if name.startswith(("ap", "softap", "swlan")):
                kind = "Hotspot"
            elif name.startswith("wl"):
                kind = "Wireless80211"
            else:
                kind = "Other"
            interfaces.append((kind, iface))
    return interfaces


def _lan_interfaces():
    """Đọc IPv4/prefix của các card đang bật."""
    if sys.platform != "win32":
        return _linux_lan_interfaces()
    powershell = shutil.which("powershell.exe")
    if not powershell:
        return []
    query = """
    [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
        Where-Object { $_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -ne 'Loopback' } |
        ForEach-Object {
            $kind = $_.NetworkInterfaceType
            $_.GetIPProperties().UnicastAddresses |
                Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } |
                ForEach-Object { "$kind $($_.Address)/$($_.IPv4Mask)" }
        }
    """
    try:
        output = subprocess.check_output(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", query],
            text=True, timeout=6,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    interfaces = []
    for line in output.splitlines():
        try:
            kind, address = line.split()
            interface = ipaddress.IPv4Interface(address)
        except ValueError:
            continue
        if interface.network.prefixlen < 31:
            interfaces.append((kind, interface))
    return interfaces


def select_route(destination: str | None = None) -> DiscoveryRoute:
    if destination and destination.startswith("127."):
        return DiscoveryRoute(None, destination)
    interfaces = _lan_interfaces()
    wifi = ("Wireless80211", "Hotspot")
    if destination and destination != LIMITED_BROADCAST:
        try:
            target = ipaddress.IPv4Address(destination)
        except ValueError:
            return DiscoveryRoute(None, destination)
        interfaces = [(kind, iface) for kind, iface in interfaces if target in iface.network]
    else:
        interfaces = [(kind, iface) for kind, iface in interfaces if kind in wifi]
    if not interfaces:
        return DiscoveryRoute(None, destination or LIMITED_BROADCAST)
    _, iface = max(interfaces, key=lambda item: (
        item[0] in wifi, item[0] == "Hotspot", item[1].network.prefixlen
    ))
    return DiscoveryRoute(str(iface.ip), destination or str(iface.network.broadcast_address))


def get_default_broadcast() -> str:
    return select_route().destination


def _send_presence(message: bytes, route: DiscoveryRoute, automatic: bool):
    destinations = [route.destination]
    if automatic and route.source and route.destination != LIMITED_BROADCAST:
        destinations.append(LIMITED_BROADCAST)
    with _make_udp_socket() as sock:
        if route.source:
            sock.bind((route.source, 0))
        sent = False
        last_error = None
        for destination in destinations:
            try:
                sock.sendto(message, (destination, UDP_PORT))
                sent = True
            except OSError as error:
                last_error = error
        if not sent and last_error is not None:
            raise last_error


def _hello(username, tcp_port, status_ref):
    return f"{UDP_HELLO}|{username}|{tcp_port}|{status_ref[0]}".encode("utf-8")


def _announcer(username, tcp_port, status_ref, stop_event, get_route, automatic):
    while not stop_event.is_set():
        try:
            _send_presence(_hello(username, tcp_port, status_ref), get_route(), automatic)
        except OSError as error:
            safe_print(f"Gửi HELLO thất bại, sẽ thử lại: {error}")
        stop_event.wait(BROADCAST_INTERVAL)


def _listener(sock, my_username, peer_manager, stop_event, notify, tcp_port, status_ref):
    """Lắng nghe gói UDP; cập nhật peer_manager; thông báo khi có peer mới/mất."""
    with sock:
        next_cleanup = time.monotonic()
        last_reply = {}
        while not stop_event.is_set():
            if time.monotonic() >= next_cleanup:
                for name in peer_manager.remove_expired_peers():
                    last_reply.pop(name, None)
                    notify("offline", name)
                next_cleanup = time.monotonic() + 0.5
            try:
                data, addr = sock.recvfrom(65535)
                parts = data.decode("utf-8").split("|")
            except (socket.timeout, UnicodeDecodeError):
                continue
            except (ConnectionResetError, ConnectionRefusedError):
                # Windows có thể báo lỗi ICMP tại recvfrom sau một lần trả lời UDP.
                continue

            if len(parts) < 2 or not parts[1] or parts[1] == my_username:
                continue

            name = parts[1]

            if parts[0] == UDP_BYE and len(parts) == 2:
                peer = peer_manager.get_peer(name)
                if peer and peer.ip == addr[0] and peer_manager.remove_peer(name):
                    last_reply.pop(name, None)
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
            # Khi chỉ một chiều broadcast tới đích, trả HELLO qua unicast.
            # Giới hạn tần suất để hai máy không trả lời nhau liên tục.
            now = time.monotonic()
            if now >= last_reply.get(name, 0):
                last_reply[name] = now + 2 * BROADCAST_INTERVAL
                try:
                    sock.sendto(_hello(my_username, tcp_port, status_ref), (addr[0], UDP_PORT))
                except OSError:
                    pass

def start_discovery(
    username: str,
    tcp_port: int,
    peer_manager: PeerManager,
    stop_event: threading.Event,
    status_ref: list = None,
    broadcast_addr: str | None = None,
    on_peer_event=None,
    *, route: DiscoveryRoute | None = None,
):
    """
    Khởi chạy các luồng UDP:
    1. Announcer: định kỳ broadcast HELLO kèm username, tcp_port, status.
    2. Listener: lắng nghe gói UDP, cập nhật peer_manager, in thông báo.
    3. Theo dõi IP/subnet khi chạy trên LAN để đổi đường gửi ngay trong phiên.

    Args:
        status_ref: list 1 phần tử ['online'|'away'] — dùng chung để cập nhật status.
        broadcast_addr: địa chỉ broadcast (dùng '127.255.255.255' khi test 1 máy).
        on_peer_event: callback(event: str, peer_name: str) khi peer online/offline.
    """
    if route is None:
        route = select_route(broadcast_addr)
    elif broadcast_addr is None:
        broadcast_addr = route.destination
    if status_ref is None:
        status_ref = ["online"]

    def refresh_route():
        nonlocal route
        while not stop_event.wait(2 * BROADCAST_INTERVAL):
            current = select_route(broadcast_addr)
            if stop_event.is_set():
                return
            if current != route:
                route = current
                safe_print(f"[LAN] Đã đổi mạng · IP nguồn {route.source or 'tự động'} · Đích {route.destination}")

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
            args=(receiver, username, peer_manager, stop_event, notify, tcp_port, status_ref),
            daemon=True,
        ),
        threading.Thread(
            target=_announcer,
            args=(username, tcp_port, status_ref, stop_event, lambda: route, broadcast_addr is None),
            daemon=True,
        ),
    ]
    if not (broadcast_addr and broadcast_addr.startswith("127.")):
        workers.append(threading.Thread(target=refresh_route, daemon=True))

    safe_print(f"[LAN] IP nguồn {route.source or 'tự động'} · Đích {route.destination} · UDP {UDP_PORT}")
    for worker in workers:
        worker.start()

    return workers

def send_bye(username: str, broadcast_addr: str | None = None, *, route: DiscoveryRoute | None = None, peers=()):
    """Gửi gói tin UDP BYE báo thoát chương trình."""
    message = f"{UDP_BYE}|{username}".encode("utf-8")
    peer_ips = {peer.ip for peer in peers}
    if peer_ips:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            for ip in peer_ips:
                try:
                    sock.sendto(message, (ip, UDP_PORT))
                except OSError:
                    continue
    automatic = route is None and broadcast_addr is None
    route = route or select_route(broadcast_addr)
    _send_presence(message, route, automatic)
