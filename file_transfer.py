import os
import threading

from common import DOWNLOAD_DIR, CHUNK_SIZE, safe_print


def _resolve_dest_path(save_dir: str, filename: str) -> str:
    """Tự động đổi tên nếu trùng file trong thư mục đích."""
    # TODO: Kiểm tra file tồn tại trong save_dir; nếu trùng thì thêm hậu tố (1), (2), ...
    pass


# ---------------------------------------------------------------------------
# Gửi file (chạy trên luồng nền)
# ---------------------------------------------------------------------------

def _send_file_worker(sock, filepath: str, filesize: int, peer_name: str):
    """Gửi nội dung file qua socket đã mở (socket đã gửi header trước đó)."""
    # TODO: Đọc file theo từng CHUNK_SIZE, gửi qua sock, hiển thị tiến độ % và đóng socket khi xong
    pass


def send_file(ip: str, port: int, sender: str, peer_name: str, filepath: str) -> bool:
    """
    Gửi file cho peer_name theo kết nối TCP mới (luồng nền).
    Trả về True nếu khởi động thành công, False nếu file không tồn tại.
    """
    # TODO: Kiểm tra filepath, gửi header FILE qua tcp_chat.send_file_header rồi chạy _send_file_worker trong thread nền
    pass


# ---------------------------------------------------------------------------
# Nhận file (gọi từ tcp_chat._handle_connection)
# ---------------------------------------------------------------------------

def receive_file(conn, header: dict, save_dir: str = DOWNLOAD_DIR):
    """
    Nhận các chunk dữ liệu từ socket conn và ghi xuống thư mục save_dir.
    Nếu kết nối bị ngắt giữa chừng → xóa file tải dở và thông báo lỗi.
    Chạy trong thread của tcp_chat nên không cần tạo thread mới.
    """
    # TODO: Nhận đủ filesize byte từ conn, ghi ra dest_path, kiểm tra dung lượng; xóa file dở nếu lỗi và đóng conn
    pass
