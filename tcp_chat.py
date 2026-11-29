import socket
import threading
from dataclasses import dataclass, field
from typing import Callable

from common import (
    TCP_MSG, TCP_FILE, TCP_BYE,
    tcp_send_frame, tcp_recv_frame,
    PeerManager, MessageStore, safe_print
)

@dataclass(eq=False)
class _Link:
    sock: socket.socket
    peer: str | None
    write_lock: threading.Lock=field(default_factory=threading.Lock)
    recevier: threading.Thread | None = None

_links: dict[socket.socket, _Link]={}
# Kết nối TCP lâu dài: username -> socket
_active_connections: dict[str, list[socket.socket]] = {}
_conn_lock = threading.Lock()     # Khóa bảo vệ danh sách và trạng thái dùng chung

_local_name: str | None = None   
# Peer đang được mở phiên chat (None = ở sảnh chính)
_current_chat_peer: list[str | None] = [None]
_current_peer: str | None = None

# Tham chiếu toàn cục đến MessageStore để xử lý unread
_message_store: MessageStore | None = None

# Callback để hiển thị tin nhắn ra giao diện (prompt_toolkit hoặc safe_print)
_on_display: Callable[[str], None] = safe_print
_stop_event: threading.Event | None = None

def init_tcp(message_store: MessageStore | None, on_display: Callable[[str], None] = None, *, my_name=None):
    """Khởi tạo tham chiếu toàn cục cho tcp_chat module."""
    # TODO: Lưu tham chiếu _message_store và _on_display
    global _message_store,_on_display,_local_name       #các phép gán bên dưới cập nhật biến của module(tcp_chat.py)
    _message_store=message_store
    _local_name=None
    set_current_chat(None)
    if on_display:
        _on_display=on_display
    else:
        _on_display=safe_print


def set_current_chat(peer_name: str | None):
    """Đặt peer đang trong phiên chat (None = ở sảnh chính)."""
    # TODO: Cập nhật _current_chat_peer[0]
    global _current_peer
    with _conn_lock:
        _current_peer=peer_name

def _check_name(name: str):
    if not name:
        raise ValueError("Tên peer phải khác rỗng và không chứa | hoặc xuống dòng")
    for character in ("|","\r","\n"):
        if character in name:
             raise ValueError("Tên peer phải khác rỗng và không chứa | hoặc xuống dòng")

def get_active_conn(peer_name: str) -> socket.socket | None:
    # TODO: Lấy socket đang hoạt động của peer_name (thread-safe)
    with _conn_lock:
        sockets=_active_connections.get(peer_name)
        if sockets:
            return sockets[0]
        return None


def _register_conn(peer_name: str, sock: socket.socket):
    # TODO: Lưu sock của peer_name vào _active_connections (thread-safe)
    with _conn_lock:
        if peer_name not in _active_connections:
            _active_connections[peer_name]=[]
        sockets=_active_connections[peer_name]
        if sock not in sockets:
            sockets.append(sock)

def _remove_conn(peer_name: str):
    # TODO: Xóa peer_name khỏi _active_connections (thread-safe)
    with _conn_lock:
        return _active_connections.pop(peer_name,[])
# xóa socket
def _close_socket(sock: socket.socket): 
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    sock.close()

# xóa thông tin trong bảng
def _discard(link: _Link) -> bool:
    with _conn_lock:
        _link.pop(link.sock,None)
        sockets=_active_connections.get(link.peer)
        if not sockets or link.sock not in sockets:
            return false
        sockets.remove(link.sock)
        if sockets:
            return False
        del _active_connections[link.peer]
        return True

# ---------------------------------------------------------------------------
# TCP Server — lắng nghe kết nối đến
# ---------------------------------------------------------------------------

# tách metadata của FILE
def _file_metadata(body: str) -> dict:
    sender,first_sep,rest=body.partition("|")
    filename,last_sep,size=rest.rpartition("|")
    _check_name(sender)

    if not first_sep or not last_sep or not filename:
        raise ValueError("Thiếu thông tin trong khung FILE")

    if not size.isascii() or not size.isdecimal():
        raise ValueError("Kích thước tệp không hợp lệ")

    error_message="FILE chỉ nhận tên tệp, không nhận đường dẫn"
    if filename in(".",".."): # thư mục hiện tại hoặc thư mục cha
        raise ValueError(error_message)
    for c in ("/", "\\", ":", "\0"):
        if c in filename:
            raise ValueError(error_message)
    
    return {"sender":sender,"filename":filename,"filesize":int(size)}

def _handle_connection(conn: socket.socket, addr, on_file_conn: Callable):
    """Xử lý 1 kết nối TCP đến (chạy trong thread riêng)."""
    # TODO: Đọc frame bằng tcp_recv_frame, phân loại TCP_MSG / TCP_FILE / TCP_BYE và xử lý tương ứng
    with _conn_lock:
        link=_links.get(conn)
        if link is None:
            link=_Link(conn,None)
            _links[conn]=link
        try:
            while True:
                payload=tcp_recv_frame(link.sock)
                if payload is None:
                    break

            kind,sep,body=payload.partition("|")
            if not sep:
                raise ValueError("Khung TCP thiếu dấu phân cách")

            if kind==TCP_FILE and link.peer is None and on_file_conn is not None :
                header = _file_metadata(body) 
                on_file_conn(link.sock,header)
                return
            sender,text_sep,text=body.partition("|")
            _check_name(sender)
            if link.peer is not None and sender != link.peer:
                raise ValueError("Tên người gửi thay đổi trên cùng kết nối chat")
            if kind==TCP_BYE and not text_sep:
                return 
            if kind!=TCP_MSG or not text_sep:
                raise ValueError("Loại hoặc cấu trúc khung TCP không hợp lệ")
            if link.peer is None:
                link.peer=sender
                _register_conn(sender,conn)
            _route_incoming_message(sender,text)
        except (OSError, ValueError) as err:
            _on_display(f"[TCP] {err}")
        finally:
            was_last_connection=_discard(link)
            _close_socket(link.sock)
            if was_last_connection:
                _on_display(f"[*] Đã đóng kết nối với {link.peer}")


def _route_incoming_message(sender_name: str, text: str):
    """Phân luồng tin nhắn đến: hiển thị ngay hoặc lưu vào unread."""
    # TODO: Nếu đang chat với sender_name thì hiển thị ngay, ngược lại lưu vào _message_store (unread) và thông báo
    with _conn_lock:
        current=_current_peer
        display_text=f"[{sender_name}] {text}"
        if current and current!= sender_name:
            display_text= "[Tin đến] " + display_text
        _on_display(display_text)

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
