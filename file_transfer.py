import os
from common import DOWNLOAD_DIR, safe_print


def send_file(ip: str, port: int, sender: str, filepath: str) -> bool:
    """Đọc file theo từng CHUNK_SIZE và gửi qua TCP tới (ip, port)."""
    if not os.path.isfile(filepath):
        safe_print(f"[LỖI] Không tìm thấy file: {filepath}")
        return False

    # TODO (Người 3): Gửi header FILE (tên file, kích thước) rồi gửi từng chunk
    filename = os.path.basename(filepath)
    safe_print(f"[FILE-STUB] Đã gửi file '{filename}' tới {ip}:{port}")
    return True


def receive_file(conn, header: dict, save_dir: str = DOWNLOAD_DIR):
    """Nhận các chunk dữ liệu từ socket conn và ghi xuống thư mục save_dir."""
    # TODO (Người 3): Đọc đủ số byte theo header['filesize'], xử lý trùng tên file và đóng conn
    pass