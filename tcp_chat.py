from logging import raiseExceptions
import socket
import threading
from dataclasses import dataclass, field
from types import NoneType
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
    closing: bool = False
    recevier: threading.Thread | None = None

_links: dict[socket.socket, _Link]={}
# Kết nối TCP lâu dài: username -> socket
_active_connections: dict[str, list[socket.socket]] = {}
_conn_lock = threading.RLock()     # Khóa bảo vệ danh sách và trạng thái dùng chung

_local_name: str | None = None   
# Peer đang được mở phiên chat (None = ở sảnh chính)
_current_chat_peer: list[str | None] = [None]
_current_peer: str | None = None

# Tham chiếu toàn cục đến MessageStore để xử lý unread
_message_store: MessageStore | None = None

# Callback để hiển thị tin nhắn ra giao diện (prompt_toolkit hoặc safe_print)
_on_display: Callable[[str], None] = safe_print
_stop_event: threading.Event | None = None

def init_tcp(message_store: MessageStore | None, on_display: Callable[[str], None] = None, local_name: str | None = None):
    """Khởi tạo tham chiếu toàn cục cho tcp_chat module."""
    # TODO: Lưu tham chiếu _message_store và _on_display
    global _message_store,_on_display,_local_name       #các phép gán bên dưới cập nhật biến của module(tcp_chat.py)
    _message_store=message_store
    _local_name=local_name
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

def current_chat():
    with _conn_lock:
        return _current_peer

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
    # bỏ đúng socket này,trả về true nếu là kết nối cuối cùng
    with _conn_lock:
        _links.pop(link.sock,None)
        sockets=_active_connections.get(link.peer)
        if not sockets or link.sock not in sockets:
            return False
        sockets.remove(link.sock)
        if sockets:
            return False
        if current_chat() == link.peer:
            set_current_chat(None)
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
    except OSError as err:
        if not link.closing and not (_stop_event and _stop_event.is_set()):
            _on_display(f"[TCP] {err}")
    except ValueError as err:
        _on_display(f"[TCP] {err}")
    finally:
        was_last_connection=_discard(link)
        _close_socket(link.sock)
        if was_last_connection and not (_stop_event and _stop_event.is_set()):
            _on_display(f"[*] Đã đóng kết nối với {link.peer}")


def _route_incoming_message(sender_name: str, text: str):
    """Phân luồng tin nhắn đến: hiển thị ngay hoặc lưu vào unread."""
    # TODO: Nếu đang chat với sender_name thì hiển thị ngay, ngược lại lưu vào _message_store (unread) và thông báo
    with _conn_lock:
        unread = sender_name != _current_peer
        line = f"{sender_name} → {_local_name or 'me'} > {text}"
        if _message_store is not None:
            _message_store.add_message(sender_name, line, is_unread=unread)
            if unread:
                count = _message_store.get_unread_count(sender_name)
                line = f"[Tin mới] {sender_name} · {count} chưa đọc · /chat {sender_name}"
        _on_display(line)


def _start_receiver(sock: socket.socket,addr,peer:str|None,on_file_conn):
    link=_Link(sock,peer)
    link.recevier=threading.Thread(
        target=_handle_connection,
        args=(sock,addr,on_file_conn),
        daemon=True,
    )
    with _conn_lock:
        if _stop_event is not None and _stop_event.is_set():
            _close_socket(sock)
            raise ConnectionError("TCP đang dừng")
        _links[sock]=link
        if peer is not None:
            _register_conn(peer,sock)
        try:
            link.recevier.start()
        except RuntimeError:
            _discard(link)
            _close_socket(sock)
            raise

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
    global _stop_event
    listener=socket.create_server(("0.0.0.0",tcp_port),family=socket.AF_INET)
    listener.settimeout(0.2)
    _stop_event=stop_event

    def accept_loop():
        try:
            with listener:
                while not stop_event.is_set():
                    try:
                        sock,address=listener.accept()
                    except socket.timeout:
                        continue
                    _start_receiver(sock,address,None,on_file_conn)
        except OSError as err:
            if not stop_event.is_set():
                _on_display(f"[TCP] lỗi lắng nghe: {err}")
        finally:
            stop_event.set()
            with _conn_lock:
                remaining=list(_links.values())
            for link in remaining:
                _close_socket(link.sock)
            for link in remaining:
                if link.recevier is not None:
                    link.recevier.join()
    address=listener.getsockname()   #(ip,port)
    port=address[1]
    thread=threading.Thread(target=accept_loop,name="tcp-accept",daemon=True)
    thread.start()
    _on_display(f"[*] TCP lắng nghe cổng {port}")
    return thread


# ---------------------------------------------------------------------------
# Gửi tin nhắn / mở kết nối lâu dài
# ---------------------------------------------------------------------------

def _dial(ip:str,port:int)->socket.socket:
    sock=socket.create_connection((ip,port),timeout=3)
    sock.settimeout(None)
    return sock

def _get_or_create_conn(ip: str, port: int, peer_name: str) -> socket.socket | None:
    """Lấy kết nối hiện có hoặc tạo mới đến (ip, port)."""
    # TODO: Kiểm tra _active_connections; nếu chưa có thì connect tới (ip, port) và lưu lại
    try:
        _check_name(peer_name)
        sock=get_active_conn(peer_name)
        if sock is None:
            sock=_dial(ip,port)
            _start_receiver(sock,(ip,port),peer_name,None)
        return sock
    except (OSError,ValueError,OverflowError) as err:
        _on_display(f"[TCP] Không mở được chat với {peer_name}:err")
        return None

def open_chat(ip:str,port:int,peer_name:str)->bool:
    sock=_get_or_create_conn(ip,port,peer_name)
    if sock is None:
        return False
    with _conn_lock:
        if sock not in _links:
            return False
        set_current_chat(peer_name)
    return True


def send_message(ip: str, port: int, sender: str, peer_name: str, text: str) -> bool:
    """Gửi tin nhắn TCP qua kết nối lâu dài đến peer_name."""
    # TODO: Lấy/tạo kết nối tới peer_name và gửi frame MSG|<sender>|<text>
    global _local_name
    link=None
    try:
        _check_name(sender)
        if _local_name is not None and sender!=_local_name:
            raise ValueError("Tên người gửi khác tên đã khởi tạo")
        sock=_get_or_create_conn(ip,port,peer_name)
        if sock is None:
            return False
        with _conn_lock:
            link=_links.get(sock)
        if link is None:
            raise ConnectionError("Peer đã đóng kết nối")
        _local_name=sender
        with link.write_lock:
            payload=f"{TCP_MSG}|{sender}|{text}"
            tcp_send_frame(link.sock,payload)
        return True
    except OSError as err:
        if link is not None:
            _discard(link)
            _close_socket(link.sock)
        _on_display(f"[TCP] gửi cho {peer_name} thất bại: {err}")
    except (ValueError,OverflowError) as err:
        _on_display(f"[TCP] {err}")
    return False



def send_file_header(ip: str, port: int, sender: str, peer_name: str,
                     filename: str, filesize: int) -> socket.socket | None:
    """
    Gửi header FILE qua kết nối TCP mới (dùng riêng cho truyền file).
    Trả về socket để file_transfer tiếp tục gửi dữ liệu.
    """
    # TODO: Mở kết nối TCP mới tới (ip, port), gửi frame FILE|<sender>|<filename>|<filesize> và trả về socket
    sock=None
    try:
        _check_name(sender)
        body=f"{sender}|{filename}|{filesize}"
        _file_metadata(body)
        sock=_dial(ip,port)
        payload=f"{TCP_FILE}|{body}"
        tcp_send_frame(sock,payload)
        return sock
    except (OSError,ValueError,OverflowError) as err:
        if sock is not None:
            _close_socket(sock)
        _on_display(f"[TCP] Không gửi được header FILE cho {peer_name}: {err}")
        return None



def close_conn(peer_name: str):
    """Gửi BYE và đóng kết nối TCP đến peer_name."""
    # TODO: Gửi frame BYE, đóng socket và xóa peer_name khỏi _active_connections
    global _current_peer
    with _conn_lock:
        closing=_remove_conn(peer_name)
        if _current_peer==peer_name:
            _current_peer=None
    for sock in closing:
        with _conn_lock:
            link=_links.get(sock)
        if link is None:
            continue     #luong nhan da dong socket nay
        link.closing = True
        with link.write_lock:
            try:
                if _local_name is not None:
                    tcp_send_frame(link.sock,f"{TCP_BYE}|{_local_name}")
            except OSError:
                pass 
            finally:
                _close_socket(link.sock)

