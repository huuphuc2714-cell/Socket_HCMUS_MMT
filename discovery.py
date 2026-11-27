import socket
import threading
import time

from common import (
    UDP_PORT, BROADCAST_INTERVAL, UDP_HELLO, UDP_BYE,
    PeerManager, safe_print
)

# Callback toàn cục để thông báo peer online/offline ra giao diện
_on_peer_event = None  # Callable[[str, str], None] nhận (event, peer_name)


def _make_udp_socket() -> socket.socket:
    """Tạo UDP socket có SO_REUSEADDR (và SO_REUSEPORT nếu hệ điều hành hỗ trợ)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)   # Linux/macOS
    except AttributeError:
        pass  # Windows không có SO_REUSEPORT — bỏ qua
    return sock


def _announcer(username: str, tcp_port: int, status_ref: list,
               broadcast_addr: str, stop_event: threading.Event):
    """Định kỳ broadcast HELLO|<name>|<tcp_port>|<status>."""
    sock = _make_udp_socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(1)
    while not stop_event.is_set():
        payload = f"{UDP_HELLO}|{username}|{tcp_port}|{status_ref[0]}"
        try:
            sock.sendto(payload.encode(), (broadcast_addr, UDP_PORT))
        except OSError:
            pass
        for _ in range(BROADCAST_INTERVAL * 10):
            if stop_event.is_set():
                break
            time.sleep(0.1)
    sock.close()


def _listener(my_username: str, peer_manager: PeerManager, stop_event: threading.Event):
    """Lắng nghe gói UDP; cập nhật peer_manager; thông báo khi có peer mới/mất."""
    sock = _make_udp_socket()
    sock.bind(("", UDP_PORT))
    sock.settimeout(1)

    known_peers: set[str] = set()

    while not stop_event.is_set():
        try:
            data, addr = sock.recvfrom(1024)
        except socket.timeout:
            # Kiểm tra peer hết hạn
            expired = peer_manager.remove_expired_peers()
            for name in expired:
                known_peers.discard(name)
                safe_print(f"[!] {name} đã offline (timeout)")
                if _on_peer_event:
                    _on_peer_event("offline", name)
            continue
        except OSError:
            break

        text = data.decode("utf-8", errors="ignore")
        parts = text.split("|")

        if parts[0] == UDP_HELLO and len(parts) >= 4:
            name, tcp_port_str, status = parts[1], parts[2], parts[3]
            # Lọc gói tin do chính mình phát ra
            if name == my_username:
                continue
            try:
                tcp_port = int(tcp_port_str)
            except ValueError:
                continue
            is_new = name not in known_peers
            peer_manager.update_peer(name, addr[0], tcp_port, status)
            if is_new:
                known_peers.add(name)
                safe_print(f"[+] {name} ({addr[0]}) vừa online")
                if _on_peer_event:
                    _on_peer_event("online", name)

        elif parts[0] == UDP_BYE and len(parts) >= 2:
            name = parts[1]
            if name == my_username:
                continue
            peer_manager.remove_peer(name)
            known_peers.discard(name)
            safe_print(f"[-] {name} đã offline (BYE)")
            if _on_peer_event:
                _on_peer_event("offline", name)

    sock.close()


def _cleaner(peer_manager: PeerManager, stop_event: threading.Event):
    """Dự phòng: định kỳ gọi remove_expired_peers (listener cũng làm điều này)."""
    while not stop_event.is_set():
        time.sleep(2)
        peer_manager.remove_expired_peers()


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
    global _on_peer_event
    _on_peer_event = on_peer_event

    if status_ref is None:
        status_ref = ["online"]

    t_ann = threading.Thread(
        target=_announcer,
        args=(username, tcp_port, status_ref, broadcast_addr, stop_event),
        daemon=True, name="udp-announcer"
    )
    t_lst = threading.Thread(
        target=_listener,
        args=(username, peer_manager, stop_event),
        daemon=True, name="udp-listener"
    )
    t_ann.start()
    t_lst.start()
    safe_print(f"[UDP] Discovery đang chạy — broadcast {broadcast_addr}:{UDP_PORT}")


def send_bye(username: str, broadcast_addr: str = "255.255.255.255"):
    """Gửi gói tin UDP BYE báo thoát chương trình."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        payload = f"{UDP_BYE}|{username}".encode()
        sock.sendto(payload, (broadcast_addr, UDP_PORT))
        sock.close()
    except OSError:
        pass
