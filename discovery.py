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
    # TODO: Tạo UDP socket và cấu hình SO_REUSEADDR / SO_REUSEPORT
    pass


def _announcer(username: str, tcp_port: int, status_ref: list,
               broadcast_addr: str, stop_event: threading.Event):
    """Định kỳ broadcast HELLO|<name>|<tcp_port>|<status>."""
    # TODO: Định kỳ gửi gói UDP HELLO mỗi BROADCAST_INTERVAL giây cho đến khi stop_event được set
    pass


def _listener(my_username: str, peer_manager: PeerManager, stop_event: threading.Event):
    """Lắng nghe gói UDP; cập nhật peer_manager; thông báo khi có peer mới/mất."""
    # TODO: Bind UDP_PORT, nhận gói HELLO/BYE, lọc gói của chính mình, cập nhật peer_manager và gọi _on_peer_event
    pass


def _cleaner(peer_manager: PeerManager, stop_event: threading.Event):
    """Dự phòng: định kỳ gọi remove_expired_peers (listener cũng làm điều này)."""
    # TODO: Định kỳ kiểm tra và xóa các peer quá hạn
    pass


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
    # TODO: Gán _on_peer_event và khởi chạy các thread daemon cho _announcer và _listener
    pass


def send_bye(username: str, broadcast_addr: str = "255.255.255.255"):
    """Gửi gói tin UDP BYE báo thoát chương trình."""
    # TODO: Gửi gói UDP BYE|<username> tới (broadcast_addr, UDP_PORT)
    pass
