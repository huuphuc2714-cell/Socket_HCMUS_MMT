import socket
import os
import threading

from common import DOWNLOAD_DIR, CHUNK_SIZE, safe_print

def _resolve_dest_path(save_dir: str, filename: str) -> str:
    """Tự động đổi tên nếu trùng file trong thư mục đích."""
    # TODO: Kiểm tra file tồn tại trong save_dir; nếu trùng thì thêm hậu tố (1), (2), ...
    os.makedirs(save_dir, exist_ok=True)

    file_name = os.path.basename(filename)
    stem, ext = os.path.splitext(file_name)

    dest = os.path.join(save_dir, file_name) 
    i = 1
    while os.path.exists(dest) :
        dest = os.path.join(save_dir, f"{stem} ({i}){ext}")
        i += 1

    return dest


# ---------------------------------------------------------------------------
# Gửi file (chạy trên luồng nền)
# ---------------------------------------------------------------------------

def _send_file_worker(sock, filepath: str, filesize: int, peer_name: str):
    """Gửi nội dung file qua socket đã mở (socket đã gửi header trước đó)."""
    # TODO: Đọc file theo từng CHUNK_SIZE, gửi qua sock, hiển thị tiến độ % và đóng socket khi xong
    try:
        with open(filepath, 'rb') as file : 
            bytes_sent = 0 
            next_milestone = 10 
            while True:
                chunk = file.read(CHUNK_SIZE)

                if not chunk:
                    break 

                sock.sendall(chunk)
                bytes_sent += len(chunk)

                if filesize > 0 :
                    percent = int(bytes_sent * 100 / filesize)
                    if percent >= next_milestone and percent < 100 :
                        safe_print(f"[File · Tiến độ] {os.path.basename(filepath)} → {peer_name}: {percent}%")
                        while next_milestone <= percent:
                            next_milestone += 10 
        safe_print(f"[File · Đã gửi] {os.path.basename(filepath)} → {peer_name} · {filesize:,} byte")
    except Exception as e:
        safe_print(f"[File · Lỗi gửi] {os.path.basename(filepath)} → {peer_name} · {e}")
    finally:
        sock.close()


def send_file(ip: str, port: int, sender: str, peer_name: str, filepath: str) -> bool:
    """
    Gửi file cho peer_name theo kết nối TCP mới (luồng nền).
    Trả về True nếu khởi động thành công, False nếu file không tồn tại.
    """
    # TODO: Kiểm tra filepath, gửi header FILE qua tcp_chat.send_file_header rồi chạy _send_file_worker trong thread nền
    if not os.path.isfile(filepath) :
        safe_print(f"[File · Lỗi gửi] Không tìm thấy tệp: {filepath}")
        return False 

    name_file = os.path.basename(filepath) 
    size_file = os.path.getsize(filepath) 

    from tcp_chat import send_file_header 
    sock = send_file_header(ip, port, sender, peer_name, name_file, size_file)
    if sock is None:
        safe_print(f"[File · Lỗi gửi] Không mở được kết nối gửi tệp tới {peer_name}.")
        return False

    thr = threading.Thread(target = _send_file_worker, args = (sock, filepath, size_file, peer_name), daemon = True)
    safe_print(f"[File · Đang gửi] {name_file} → {peer_name}")
    thr.start()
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
    # TODO: Nhận đủ filesize byte từ conn, ghi ra dest_path, kiểm tra dung lượng; xóa file dở nếu lỗi và đóng conn
    sender = header["sender"]
    filename = header["filename"]
    filesize = int(header['filesize'])

    des_path = _resolve_dest_path(save_dir, filename)

    byte_rec = 0 
    done = False
    try:
        with open(des_path, 'wb') as file : 
            while byte_rec < filesize :
                remaining = filesize - byte_rec 
                chunk = conn.recv(min(CHUNK_SIZE, remaining))

                if not chunk :
                    safe_print(f"Bi mat ket noi")
                    break 

                file.write(chunk)
                byte_rec += len(chunk)
        
        if byte_rec == filesize :
            done = True
            safe_print(f"[File · Đã nhận] {filename} từ {sender}\n      Đã lưu: {des_path}")
        else:
            safe_print(f"Chi nhan duoc {byte_rec} bytes trong {filesize} bytes")
    except Exception as e:
        safe_print(f"Loi {e}")
    finally:
        if not done and os.path.exists(des_path):
            os.remove(des_path)
        conn.close()
