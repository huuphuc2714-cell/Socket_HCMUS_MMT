import socket
import threading

from common import (
    UDP_PORT, BROADCAST_INTERVAL, UDP_HELLO, UDP_BYE, PeerManager, safe_print
)

# Callback toàn cục để thông báo peer online/offline ra giao diện
_on_peer_event = None  # Callable[[str, str], None] nhận (event, peer_name)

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

def _announcer(username: str, tcp_port: int, status_ref: list, broadcast_addr: str, stop_event: threading.Event):
    """Định kỳ broadcast HELLO|<name>|
    <tcp_port>|<status>."""
    with _make_udp_socket() as sock:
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
        while not stop_event.is_set():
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

            if peer_manager.update_peer(name, addr[0], port, status):
                notify("online", name)

def _cleaner(peer_manager: PeerManager, stop_event: threading.Event, notify):
    """Dự phòng: định kỳ gọi remove_expired_peers (listener cũng làm điều này)."""
    while not stop_event.wait(0.5):
        for name in peer_manager.remove_expired_peers():
            notify("offline", name)

def start_discovery(
    username: str,
    tcp_port: int,
    peer_manager: PeerManager,
    stop_event: threading.Event,
    status_ref: list = None,
    broadcast_addr: str = "255.255.255.255",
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
            args=(username, tcp_port, status_ref, broadcast_addr, stop_event),
            daemon=True,
        ),
        threading.Thread(
            target=_cleaner,
            args=(peer_manager, stop_event, notify),
            daemon=True,
        ),
    ]

    for worker in workers:
        worker.start()

    return workers

def send_bye(username: str, broadcast_addr: str = "255.255.255.255"):
    """Gửi gói tin UDP BYE báo thoát chương trình."""
    with _make_udp_socket() as sock:
        message = f"{UDP_BYE}|{username}"
        sock.sendto(message.encode("utf-8"), (broadcast_addr, UDP_PORT))
