import threading
from typing import Callable
from common import safe_print


def start_tcp_server(
    tcp_port: int,
    on_message: Callable[[str, str], None],
    on_file_conn: Callable,
    stop_event: threading.Event,
):
    """
    Mở TCP Server lắng nghe ở tcp_port.
    Khi có kết nối đến:
    - Nếu là gói tin CHAT -> gọi on_message(sender, text)
    - Nếu là gói tin FILE -> chuyển socket sang cho on_file_conn(conn, header) xử lý
    """
    # TODO (Người 2): Tạo TCP socket, bind, listen và tách luồng cho mỗi kết nối
    safe_print(f"[TCP-STUB] Đang giả lập lắng nghe TCP tại cổng {tcp_port}")


def send_message(ip: str, port: int, sender: str, text: str) -> bool:
    """Kết nối TCP đến (ip, port) và gửi tin nhắn."""
    # TODO (Người 2): Đóng gói header + payload và gửi qua TCP socket
    safe_print(f"[TCP-STUB] Đã gửi tới {ip}:{port} -> '{text}'")
    return True