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
    global _message_store, _on_display
    _message_store = message_store
    if on_display:
        _on_display = on_display


def set_current_chat(peer_name: str | None):
    """Đặt peer đang trong phiên chat (None = ở sảnh chính)."""
    _current_chat_peer[0] = peer_name


def get_active_conn(peer_name: str) -> socket.socket | None:
    with _conn_lock:
        return _active_connections.get(peer_name)


def _register_conn(peer_name: str, sock: socket.socket):
    with _conn_lock:
        _active_connections[peer_name] = sock


def _remove_conn(peer_name: str):
    with _conn_lock:
        _active_connections.pop(peer_name, None)


# ---------------------------------------------------------------------------
# TCP Server — lắng nghe kết nối đến
# ---------------------------------------------------------------------------

def _handle_connection(conn: socket.socket, addr, on_file_conn: Callable):
    """Xử lý 1 kết nối TCP đến (chạy trong thread riêng)."""
    sender_name = None
    try:
        while True:
            payload = tcp_recv_frame(conn)
            if payload is None:
                break  # Kết nối đóng

            parts = payload.split("|", 3)
            msg_type = parts[0]

            if msg_type == TCP_MSG and len(parts) >= 3:
                sender_name = parts[1]
                text = parts[2]
                _register_conn(sender_name, conn)
                _route_incoming_message(sender_name, text)

            elif msg_type == TCP_FILE and len(parts) >= 4:
                sender_name = parts[1]
                filename = parts[2]
                try:
                    filesize = int(parts[3])
                except ValueError:
                    continue
                header = {"sender": sender_name, "filename": filename, "filesize": filesize}
                # Bàn giao socket sang file_transfer để nhận file
                on_file_conn(conn, header)
                return  # file_transfer chịu trách nhiệm đóng conn

            elif msg_type == TCP_BYE and len(parts) >= 2:
                sender_name = parts[1]
                _on_display(f"[-] {sender_name} đã đóng kết nối")
                break

    except OSError:
        pass
    finally:
        conn.close()
        if sender_name:
            _remove_conn(sender_name)


def _route_incoming_message(sender_name: str, text: str):
    """Phân luồng tin nhắn đến: hiển thị ngay hoặc lưu vào unread."""
    if _current_chat_peer[0] == sender_name:
        # Đang chat với người này → hiển thị ngay
        _on_display(f"[{sender_name}]: {text}")
        if _message_store:
            _message_store.add_message(sender_name, f"[{sender_name}]: {text}", is_unread=False)
    else:
        # Không phải đối tác hiện tại → lưu unread và thông báo
        if _message_store:
            _message_store.add_message(sender_name, f"[{sender_name}]: {text}", is_unread=True)
            count = _message_store.get_unread_count(sender_name)
            _on_display(f"[*] New message from {sender_name} ({count} unread)")
        else:
            _on_display(f"[{sender_name}]: {text}")


def start_tcp_server(
    tcp_port: int,
    on_file_conn: Callable,
    stop_event: threading.Event,
):
    """
    Mở TCP Server lắng nghe ở tcp_port.
    Mỗi kết nối đến được tách ra 1 thread riêng (one thread per connection).
    """
    def _server():
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("0.0.0.0", tcp_port))
        srv.listen(10)
        srv.settimeout(1)
        safe_print(f"[TCP] Server lắng nghe tại cổng {tcp_port}")
        while not stop_event.is_set():
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(
                target=_handle_connection,
                args=(conn, addr, on_file_conn),
                daemon=True
            )
            t.start()
        srv.close()

    threading.Thread(target=_server, daemon=True, name="tcp-server").start()


# ---------------------------------------------------------------------------
# Gửi tin nhắn / mở kết nối lâu dài
# ---------------------------------------------------------------------------

def _get_or_create_conn(ip: str, port: int, peer_name: str) -> socket.socket | None:
    """Lấy kết nối hiện có hoặc tạo mới đến (ip, port)."""
    with _conn_lock:
        sock = _active_connections.get(peer_name)
        if sock:
            return sock
    # Tạo kết nối mới
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((ip, port))
        with _conn_lock:
            _active_connections[peer_name] = sock
        return sock
    except OSError as e:
        safe_print(f"[LỖI] Không thể kết nối tới {peer_name} ({ip}:{port}): {e}")
        return None


def send_message(ip: str, port: int, sender: str, peer_name: str, text: str) -> bool:
    """Gửi tin nhắn TCP qua kết nối lâu dài đến peer_name."""
    sock = _get_or_create_conn(ip, port, peer_name)
    if sock is None:
        return False
    payload = f"{TCP_MSG}|{sender}|{text}"
    try:
        tcp_send_frame(sock, payload)
        return True
    except OSError as e:
        safe_print(f"[LỖI] Gửi tin thất bại: {e}")
        _remove_conn(peer_name)
        return False


def send_file_header(ip: str, port: int, sender: str, peer_name: str,
                     filename: str, filesize: int) -> socket.socket | None:
    """
    Gửi header FILE qua kết nối TCP mới (dùng riêng cho truyền file).
    Trả về socket để file_transfer tiếp tục gửi dữ liệu.
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((ip, port))
        payload = f"{TCP_FILE}|{sender}|{filename}|{filesize}"
        tcp_send_frame(sock, payload)
        return sock
    except OSError as e:
        safe_print(f"[LỖI] Không thể gửi header file: {e}")
        return None


def close_conn(peer_name: str):
    """Gửi BYE và đóng kết nối TCP đến peer_name."""
    sock = get_active_conn(peer_name)
    if sock:
        try:
            tcp_send_frame(sock, f"{TCP_BYE}|{peer_name}")
            sock.close()
        except OSError:
            pass
        _remove_conn(peer_name)
