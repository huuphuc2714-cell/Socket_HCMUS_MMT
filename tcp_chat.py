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
class _Link:                 # lớp chứa thông tin của một đầu kết nối tcp
    sock: socket.socket
    peer: str | None       # tên người ở đầu kia
    write_lock: threading.Lock=field(default_factory=threading.Lock)  # ngăn nhiều luồng ghi dữ liệu đồng thời lên cùng socket
    closing: bool = False    # kết nối đang đóng hay không
    receiver: threading.Thread | None = None   #luồng phụ trách nhận dữ liệu
    chat_started: bool=False    # bắt đầu xử lý gửi hoặc nhận msg hay chưa

_links: dict[socket.socket, _Link]={}   # dictionary ánh xạ từ socket sang đối tượng _Link
_active_connections: dict[str, list[socket.socket]] = {}   # dictionary ánh xạ từ tên người dùng sang danh sách socket chat
_conn_lock = threading.RLock()     # khóa bảo vệ danh sách và trạng thái dùng chung
_local_name: str | None = None     # tên của chính mình
_current_peer: str | None = None  # người mà mình đang mở giao diện chat(None=ở sảnh)
_message_store: MessageStore | None = None    # lịch sử và tin nhắn chưa đọc
_on_display: Callable[[str], None] = safe_print   # hiển thị nội dung lên giao diện
_stop_event: threading.Event | None = None   # biến sự kiện dùng để yêu cầu dừng hoạt động tcp


def init_tcp(message_store: MessageStore | None, on_display: Callable[[str], None] = None, local_name: str | None = None):
    """Khởi tạo tên người dùng, kho tin nhắn và hàm hiển thị."""
    global _message_store,_on_display,_local_name       
    _message_store=message_store
    _local_name=local_name
    set_current_chat(None)
    if on_display:
        _on_display=on_display
    else:
        _on_display=safe_print


def set_current_chat(peer_name: str | None):
    """Chọn người đang chat và hiển thị các tin chưa đọc của người đó."""
    global _current_peer
    with _conn_lock:
        _current_peer=peer_name
        if peer_name is not None and _message_store is not None:
            count=_message_store.get_unread_count(peer_name)
            if count:
                unread=_message_store.get_messages(peer_name)[-count:]
                title=f"{len(unread)} tin chưa đọc từ {peer_name}:"
                _on_display("\n".join([title,*unread]))

def current_chat():
    """Trả về tên người đang chat hoặc None nếu ở Home."""
    with _conn_lock:
        return _current_peer

def _check_name(name: str):
    """Kiểm tra tên có rỗng hoặc chứa ký tự không hợp lệ hay không."""
    if not name:
        raise ValueError("Tên peer phải khác rỗng và không chứa | hoặc xuống dòng")
    for character in ("|","\r","\n"):
        if character in name:
             raise ValueError("Tên peer phải khác rỗng và không chứa | hoặc xuống dòng")

def get_active_conn(peer_name: str) -> socket.socket | None:
    """Tìm socket đầu tiên đã đăng ký của một người."""
    with _conn_lock:
        sockets=_active_connections.get(peer_name)
        if sockets:
            return sockets[0]
        return None

def _register_conn(peer_name: str, sock: socket.socket):
    """Đăng ký socket vào _active_connections"""
    with _conn_lock:
        if peer_name not in _active_connections:
            _active_connections[peer_name]=[]
        sockets=_active_connections[peer_name]
        if sock not in sockets:
            sockets.append(sock)

def _detach_chat(peer_name: str) -> list[_Link]:
    """Tách toàn bộ socket của một người khỏi danh sách đang hoạt động và đánh dấu đang đóng."""
    with _conn_lock:
        sockets=_active_connections.pop(peer_name,[])
        links=[_links[sock] for sock in sockets]
        for link in links:
            link.closing=True
        if _current_peer==peer_name:
            set_current_chat(None)
        return links

def _close_socket(sock: socket.socket): 
    """Dừng gửi, nhận và đóng socket."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    sock.close()


def _discard(link: _Link) -> bool:
    """Xóa thông tin của một socket khỏi các bảng quản lý."""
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

def _finish_link(link: _Link):
    """Dọn dẹp thông tin, thông báo khi cần và đóng socket."""
    with _conn_lock:
        link.closing=True
        was_current=link.peer is not None and _current_peer==link.peer
        was_last=_discard(link)
        if was_last and not(_stop_event and _stop_event.is_set()):
            message=f"[*] Đã đóng socket với {link.peer}."
            if was_current:
                message+=" Đã về Home."
            _on_display(message)
    _close_socket(link.sock)

def _receive_bye(link: _Link,sender: str):
    """Xử lý thông báo BYE và dọn những kết nối phụ chưa bắt đầu chat."""
    with _conn_lock:
        if link.closing:
            return
        sockets=list(_active_connections.get(sender,[]))
        for sock in sockets:
            other=_links[sock]
            if other is not link and not other.chat_started:
                _finish_link(other)

# ---------------------------------------------------------------------------
# TCP Server — lắng nghe kết nối đến
# ---------------------------------------------------------------------------

def _file_metadata(body: str) -> dict:
    """Tách và kiểm tra tên người gửi, tên file, kích thước file."""
    sender,first_sep,rest=body.partition("|")
    filename,last_sep,size=rest.rpartition("|")
    _check_name(sender)

    if not first_sep or not last_sep or not filename:
        raise ValueError("Thiếu thông tin trong khung FILE")

    if not size.isascii() or not size.isdecimal():
        raise ValueError("Kích thước tệp không hợp lệ")

    error_message="FILE chỉ nhận tên tệp, không nhận đường dẫn"
    if filename in(".",".."):  # thư mục hiện tại hoặc thư mục cha
        raise ValueError(error_message)
    for c in ("/", "\\", ":", "\0"):
        if c in filename:
            raise ValueError(error_message)
    
    return {"sender":sender,"filename":filename,"filesize":int(size)}

def _handle_connection(conn: socket.socket, addr, on_file_conn: Callable):
    """Liên tục nhận dữ liệu và phân loại MSG, FILE, BYE"""
    with _conn_lock:
        link=_links.get(conn)
        if link is None:
            return
    try:
        while True:
            payload=tcp_recv_frame(link.sock)
            if payload is None:
                break

            kind,sep,body=payload.partition("|")
            if not sep:
                raise ValueError("Khung TCP thiếu dấu phân cách")

            if kind==TCP_FILE:
                if link.peer is not None or on_file_conn is None:
                    raise ValueError("File cần một kết nối TCP riêng")
                header = _file_metadata(body) 
                on_file_conn(link.sock,header)
                return
            sender,text_sep,text=body.partition("|")
            _check_name(sender)
            if link.peer is not None and sender != link.peer:
                raise ValueError("Tên người gửi thay đổi trên cùng kết nối chat")
            if kind==TCP_BYE and not text_sep:
                _receive_bye(link,sender)
                return 
            if kind!=TCP_MSG or not text_sep:
                raise ValueError("Loại hoặc cấu trúc khung TCP không hợp lệ")
            with _conn_lock:
                if link.closing:
                    return
                if link.peer is None:
                    link.peer=sender
                    _register_conn(sender,conn)
                link.chat_started=True
                _route_incoming_message(sender,text)
    except OSError as err:
        if not link.closing and not (_stop_event and _stop_event.is_set()):
            _on_display(f"[TCP] {err}")
    except ValueError as err:
        _on_display(f"[TCP] {err}")
    finally:
        _finish_link(link)

def _route_incoming_message(sender_name: str, text: str):
    """Lưu tin nhắn, xác định trạng thái chưa đọc và hiển thị."""
    with _conn_lock:
        is_unread=_current_peer!=sender_name
        message=f"[{sender_name}] {text}"
        
        if _message_store is not None:
            _message_store.add_message(sender_name,message,is_unread=is_unread)   #is_unread giá trị là bool(T/F)

        if is_unread:
            display_text=f"[Tin đến] {message}"
        else:
            display_text=message
        _on_display(display_text)
   
def _enable_keepalive(sock: socket.socket):
    """Cấu hình TCP Keepalive để hỗ trợ phát hiện mất kết nối."""
    idle_seconds = 15
    interval_seconds = 3
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "SIO_KEEPALIVE_VALS"):
            sock.ioctl(socket.SIO_KEEPALIVE_VALS,
                       (1, idle_seconds * 1000, interval_seconds * 1000))
        elif all(hasattr(socket, key) for key in
                 ("TCP_KEEPIDLE", "TCP_KEEPINTVL", "TCP_KEEPCNT")):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, idle_seconds)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, interval_seconds)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
    except OSError as err:
        _on_display(f"[TCP] Hệ điều hành từ chối cấu hình keepalive: {err}")

def _start_receiver(sock: socket.socket,addr,peer:str|None,on_file_conn):
    """Tạo _Link, đăng ký kết nối khi biết tên và khởi chạy luồng nhận."""
    _enable_keepalive(sock)
    link=_Link(sock,peer)
    link.receiver=threading.Thread(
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
            link.receiver.start()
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
    Mở cổng TCP và khởi chạy luồng lắng nghe.
    Mỗi kết nối đến được tách ra 1 thread riêng.
    """
    global _stop_event
    listener=socket.create_server(("0.0.0.0",tcp_port),family=socket.AF_INET)
    listener.settimeout(0.2)
    _stop_event=stop_event

    def accept_loop():
        """Liên tục chấp nhận kết nối mới và xử lý khi server dừng."""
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
                if link.receiver is not None:
                    link.receiver.join()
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
    """Tạo kết nối TCP đến IP và port của máy khác."""
    sock=socket.create_connection((ip,port),timeout=3)
    sock.settimeout(None)
    return sock

def _get_or_create_conn(ip: str, port: int, peer_name: str) -> socket.socket | None:
    """Lấy kết nối hiện có hoặc tạo mới đến (ip, port)."""
    try:
        _check_name(peer_name)
        sock=get_active_conn(peer_name)
        if sock is None:
            if ip is None or port is None:
                raise ConnectionError("Thiếu địa chỉ của peer để kết nối lại")
            sock=_dial(ip,port)
            _start_receiver(sock,(ip,port),peer_name,None)
        return sock
    except (OSError,ValueError,OverflowError) as err:
        _on_display(f"[TCP] Không mở được chat với {peer_name}: {err}")
        return None

def open_chat(ip:str,port:int,peer_name:str)->bool:
    """Thiết lập kết nối và mở giao diện chat với một người."""
    sock=_get_or_create_conn(ip,port,peer_name)
    if sock is None:
        return False
    with _conn_lock:
        link=_links.get(sock)
        if link is None or link.closing:
            return False
        set_current_chat(peer_name)
    return True

def send_message(ip: str, port: int, sender: str, peer_name: str, text: str) -> bool:
    """Gửi tin nhắn TCP qua kết nối lâu dài đến peer_name."""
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
            with _conn_lock:
                if link.closing:
                    return False
                link.chat_started = True
            payload=f"{TCP_MSG}|{sender}|{text}"
            tcp_send_frame(link.sock,payload)
        return True
    except OSError as err:
        if link is not None:
            _finish_link(link)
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
    for link in _detach_chat(peer_name):
        with link.write_lock:
            try: 
                if _local_name is not None:
                    tcp_send_frame(link.sock,f"{TCP_BYE}|{_local_name}")
            except OSError:
                pass
            finally:
                _close_socket(link.sock)

