import os
import threading

from common import DOWNLOAD_DIR, CHUNK_SIZE, safe_print


def _resolve_dest_path(save_dir: str, filename: str) -> str:
    """Tự động đổi tên nếu trùng file trong thư mục đích."""
    dest = os.path.join(save_dir, filename)
    if not os.path.exists(dest):
        return dest
    base, ext = os.path.splitext(filename)
    counter = 1
    while True:
        new_name = f"{base}({counter}){ext}"
        dest = os.path.join(save_dir, new_name)
        if not os.path.exists(dest):
            return dest
        counter += 1


# ---------------------------------------------------------------------------
# Gửi file (chạy trên luồng nền)
# ---------------------------------------------------------------------------

def _send_file_worker(sock, filepath: str, filesize: int, peer_name: str):
    """Gửi nội dung file qua socket đã mở (socket đã gửi header trước đó)."""
    sent = 0
    try:
        with open(filepath, "rb") as f:
            while sent < filesize:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                sock.sendall(chunk)
                sent += len(chunk)
                pct = sent * 100 // filesize
                print(f"\r[FILE] Đang gửi... {pct:3d}%", end="", flush=True)
        print()  # xuống dòng sau khi xong
        if sent == filesize:
            safe_print(f"[FILE] Đã gửi xong '{os.path.basename(filepath)}' tới {peer_name}")
        else:
            safe_print(f"[FILE] Gửi không hoàn chỉnh ({sent}/{filesize} bytes)")
    except OSError as e:
        safe_print(f"[LỖI] Gửi file thất bại: {e}")
    finally:
        sock.close()


def send_file(ip: str, port: int, sender: str, peer_name: str, filepath: str) -> bool:
    """
    Gửi file cho peer_name theo kết nối TCP mới (luồng nền).
    Trả về True nếu khởi động thành công, False nếu file không tồn tại.
    """
    if not os.path.isfile(filepath):
        safe_print(f"[LỖI] Không tìm thấy file: {filepath}")
        return False

    filesize = os.path.getsize(filepath)
    filename = os.path.basename(filepath)

    # Import ở đây để tránh circular import
    import tcp_chat
    sock = tcp_chat.send_file_header(ip, port, sender, peer_name, filename, filesize)
    if sock is None:
        return False

    t = threading.Thread(
        target=_send_file_worker,
        args=(sock, filepath, filesize, peer_name),
        daemon=True,
        name=f"file-send-{filename}"
    )
    t.start()
    safe_print(f"[FILE] Đang gửi '{filename}' ({filesize} bytes) tới {peer_name}...")
    return True


# ---------------------------------------------------------------------------
# Nhận file (gọi từ tcp_chat._handle_connection)
# ---------------------------------------------------------------------------

def receive_file(conn, header: dict, save_dir: str = DOWNLOAD_DIR):
    """
    Nhận các chunk dữ liệu từ socket conn và ghi xuống thư mục save_dir.
    Nếu kết nối bị ngắt giữa chừng → xóa file tải dở và thông báo lỗi.
    Chạy trong thread của tcp_chat nên không cần tạo thread mới.
    """
    filename = header.get("filename", "unknown_file")
    filesize = header.get("filesize", 0)
    sender  = header.get("sender", "unknown")

    dest_path = _resolve_dest_path(save_dir, filename)
    received = 0

    safe_print(f"[FILE] Đang nhận '{filename}' ({filesize} bytes) từ {sender}...")

    try:
        with open(dest_path, "wb") as f:
            while received < filesize:
                to_read = min(CHUNK_SIZE, filesize - received)
                try:
                    chunk = conn.recv(to_read)
                except OSError as e:
                    raise ConnectionError(f"Mất kết nối khi đang nhận file: {e}")
                if not chunk:
                    raise ConnectionError("Kết nối đóng trước khi nhận đủ dữ liệu")
                f.write(chunk)
                received += len(chunk)
                pct = received * 100 // filesize if filesize else 0
                print(f"\r[FILE] Đang nhận... {pct:3d}%", end="", flush=True)
        print()  # xuống dòng

        # Kiểm tra dung lượng khớp
        actual = os.path.getsize(dest_path)
        if actual == filesize:
            safe_print(f"[FILE] Nhận xong '{filename}' → {dest_path}")
        else:
            safe_print(f"[FILE] Cảnh báo: dung lượng không khớp ({actual}/{filesize} bytes)")

    except ConnectionError as e:
        safe_print(f"\n[LỖI] {e}")
        # Xóa file tải dở
        if os.path.exists(dest_path):
            try:
                os.remove(dest_path)
                safe_print(f"[FILE] Đã xóa file tải dở: {dest_path}")
            except OSError:
                pass
    finally:
        try:
            conn.close()
        except OSError:
            pass
