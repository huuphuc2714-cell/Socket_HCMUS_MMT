import socket
import threading
from typing import Callable

from common import (
    TCP_MSG, TCP_FILE, TCP_BYE,
    tcp_send_frame, tcp_recv_frame,
    PeerManager, MessageStore, safe_print
)

# Kết nối TCP lâu dài: username -> socket
_active_connections: dict[str, socket.socket] = {}
_conn_lock = threading.Lock()

# Peer đang được mở phiên chat (None = ở sảnh chính)
_current_chat_peer: list[str | None] = [None]

# Tham chiếu toàn cục đến MessageStore để xử lý unread
_message_store: MessageStore | None = None

# Callback để hiển thị tin nhắn ra giao diện (prompt_toolkit hoặc safe_print)
_on_display: Callable[[str], None] = safe_print


def init_tcp(message_store: MessageStore, on_display: Callable[[str], None] = None):
    """Khởi tạo tham chiếu toàn cục cho tcp_chat module."""
    # TODO: Lưu tham chiếu _message_store và _on_display
    pass


def set_current_chat(peer_name: str | None):
    """Đặt peer đang trong phiên chat (None = ở sảnh chính)."""
    # TODO: Cập nhật _current_chat_peer[0]
    pass


def get_active_conn(peer_name: str) -> socket.socket | None:
    # TODO: Lấy socket đang hoạt động của peer_name (thread-safe)
    pass


def _register_conn(peer_name: str, sock: socket.socket):
    # TODO: Lưu sock của peer_name vào _active_connections (thread-safe)
    pass


def _remove_conn(peer_name: str):
    # TODO: Xóa peer_name khỏi _active_connections (thread-safe)
    pass


# ---------------------------------------------------------------------------
# TCP Server — lắng nghe kết nối đến
# ---------------------------------------------------------------------------

def _handle_connection(conn: socket.socket, addr, on_file_conn: Callable):
    """Xử lý 1 kết nối TCP đến (chạy trong thread riêng)."""
    # TODO: Đọc frame bằng tcp_recv_frame, phân loại TCP_MSG / TCP_FILE / TCP_BYE và xử lý tương ứng
    pass


def _route_incoming_message(sender_name: str, text: str):
    """Phân luồng tin nhắn đến: hiển thị ngay hoặc lưu vào unread."""
    # TODO: Nếu đang chat với sender_name thì hiển thị ngay, ngược lại lưu vào _message_store (unread) và thông báo
    pass


def start_tcp_server(
    tcp_port: int,
    on_file_conn: Callable,
    stop_event: threading.Event,
):
    """
    Mở TCP Server lắng nghe ở tcp_port.
    Mỗi kết nối đến được tách ra 1 thread riêng (one thread per connection).
    """
    # TODO: Khởi chạy thread server bind 0.0.0.0:tcp_port, accept kết nối và tạo thread _handle_connection
    pass


# ---------------------------------------------------------------------------
# Gửi tin nhắn / mở kết nối lâu dài
# ---------------------------------------------------------------------------

def _get_or_create_conn(ip: str, port: int, peer_name: str) -> socket.socket | None:
    """Lấy kết nối hiện có hoặc tạo mới đến (ip, port)."""
    # TODO: Kiểm tra _active_connections; nếu chưa có thì connect tới (ip, port) và lưu lại
    pass


def send_message(ip: str, port: int, sender: str, peer_name: str, text: str) -> bool:
    """Gửi tin nhắn TCP qua kết nối lâu dài đến peer_name."""
    # TODO: Lấy/tạo kết nối tới peer_name và gửi frame MSG|<sender>|<text>
    pass


def send_file_header(ip: str, port: int, sender: str, peer_name: str,
                     filename: str, filesize: int) -> socket.socket | None:
    """
    Gửi header FILE qua kết nối TCP mới (dùng riêng cho truyền file).
    Trả về socket để file_transfer tiếp tục gửi dữ liệu.
    """
    # TODO: Mở kết nối TCP mới tới (ip, port), gửi frame FILE|<sender>|<filename>|<filesize> và trả về socket
    pass


def close_conn(peer_name: str):
    """Gửi BYE và đóng kết nối TCP đến peer_name."""
    # TODO: Gửi frame BYE, đóng socket và xóa peer_name khỏi _active_connections
    pass
