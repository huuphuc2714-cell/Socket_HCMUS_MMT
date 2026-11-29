import os
import struct
import threading
import time
from dataclasses import dataclass, field
from collections import deque

# --- CẤU HÌNH MẠNG ---
UDP_PORT = 9999           # Cổng cố định dùng cho UDP Discovery (khớp udp_broadcast_demo.py)
BROADCAST_INTERVAL = 3    # Giây: chu kỳ gửi gói tin báo danh
PEER_TIMEOUT = 10         # Giây: quá thời gian này không thấy phản hồi sẽ xóa khỏi danh sách
CHUNK_SIZE = 4096         # Byte: kích thước mỗi mảnh khi truyền file (4KB)
DOWNLOAD_DIR = "downloads"

# --- PROTOCOL CONSTANTS ---
# UDP payload format:
#   HELLO|<name>|<tcp_port>|<status>
#   BYE|<name>
UDP_HELLO = "HELLO"
UDP_BYE   = "BYE"

# TCP Framing: mỗi gói tin gồm 4-byte length header (big-endian uint32) + payload
# Payload format:
#   MSG|<sender>|<text>
#   FILE|<sender>|<filename>|<filesize>
#   BYE|<sender>
TCP_MSG  = "MSG"
TCP_FILE = "FILE"
TCP_BYE  = "BYE"

_FRAME_LENGTH=struct.Struct("!I")
MAX_FRAME_BYTES=1024*1024

def tcp_send_frame(sock, payload: str):
    """Đóng gói payload (str) thành frame có 4-byte length header và gửi qua sock."""
    data=payload.encode("utf-8")

    if len(data)>MAX_FRAME_BYTES:
        raise ValueError("Khung TCP vượt giới hạn 1 MiB")

    header=_FRAME_LENGTH.pack(len(data))
    sock.sendall(header + data)


def tcp_recv_frame(sock) -> str | None:
    """Đọc 1 frame hoàn chỉnh từ sock, trả về payload str hoặc None nếu kết nối đóng."""
    header=_recv_exact(sock,_FRAME_LENGTH.size)
    if header is None:
        return None

    length,=_FRAME_LENGTH.unpack(header)
    if length > MAX_FRAME_BYTES:
        raise ValueError("Khung TCP vượt giới hạn 1 MiB")
    data=_recv_exact(sock,length)
    if data is None:
        raise ConnectionError("Mất kết nối sau khi nhận header")

    return data.decode("utf-8")


def _recv_exact(sock, n: int) -> bytes | None:
    """Đọc đúng n byte từ sock; trả về None nếu kết nối đóng."""
    data=bytearray()

    while len(data) < n:
        remaining=n-len(data)
        chunk=sock.recv(min(remaining,65536))

        if not chunk:
            if not data:
                return None
            raise ConnectionError(f"Mới nhận {len(data)}/{n} byte thì mất kết nối")
        data.extend(chunk)
    return bytes(data)

# Khóa đồng bộ màn hình console để tin nhắn đến không làm vỡ dòng đang gõ
console_lock = threading.Lock()


def safe_print(message: str):
    """In ra console an toàn (dùng khi chưa tích hợp prompt_toolkit)."""
    with console_lock:
        print(message,flush=True)


@dataclass
class Peer:
    username: str
    ip: str
    tcp_port: int
    last_seen: float = 0.0
    status: str = "online"   # "online" hoặc "away"


# --- Lưu trữ tin nhắn chưa đọc ---
@dataclass
class _PeerMessages:
    messages: deque = field(default_factory=deque)
    unread: int = 0


class MessageStore:
    """Lưu tin nhắn theo từng peer, theo dõi số unread (thread-safe)."""
    def __init__(self):
        # TODO: Khởi tạo _store và _lock
        pass

    def add_message(self, peer_name: str, text: str, is_unread: bool = True):
        # TODO: Thêm tin nhắn vào hàng đợi của peer_name và tăng unread nếu is_unread=True
        pass

    def get_messages(self, peer_name: str) -> list[str]:
        """Lấy danh sách tin nhắn và đánh dấu đã đọc."""
        # TODO: Trả về danh sách tin nhắn của peer_name và reset unread về 0
        pass

    def get_unread_count(self, peer_name: str) -> int:
        # TODO: Trả về số tin nhắn chưa đọc của peer_name
        pass

    def mark_read(self, peer_name: str):
        # TODO: Đặt lại unread của peer_name về 0
        pass


class PeerManager:
    """Quản lý danh sách người dùng online (an toàn đa luồng)."""
    def __init__(self):
        # TODO: Khởi tạo _peers và _lock
        pass

    def update_peer(self, username: str, ip: str, tcp_port: int, status: str = "online"):
        # TODO: Thêm hoặc cập nhật thông tin Peer kèm thời gian last_seen hiện tại
        pass

    def remove_peer(self, username: str):
        # TODO: Xóa peer theo username
        pass

    def remove_expired_peers(self) -> list[str]:
        """Xóa peer timeout; trả về danh sách tên đã xóa."""
        # TODO: Kiểm tra các peer quá PEER_TIMEOUT, xóa và trả về danh sách username đã xóa
        pass

    def get_peer(self, username: str) -> Peer | None:
        # TODO: Lấy đối tượng Peer theo username
        pass

    def list_peers(self) -> list[Peer]:
        # TODO: Trả về danh sách toàn bộ Peer đang online
        pass

    def set_status(self, username: str, status: str):
        # TODO: Cập nhật trạng thái ("online" | "away") cho peer
        pass


os.makedirs(DOWNLOAD_DIR, exist_ok=True)
