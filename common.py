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


def tcp_send_frame(sock, payload: str):
    """Đóng gói payload (str) thành frame có 4-byte length header và gửi qua sock."""
    data = payload.encode("utf-8")
    header = struct.pack(">I", len(data))
    sock.sendall(header + data)


def tcp_recv_frame(sock) -> str | None:
    """Đọc 1 frame hoàn chỉnh từ sock, trả về payload str hoặc None nếu kết nối đóng."""
    raw_len = _recv_exact(sock, 4)
    if raw_len is None:
        return None
    length = struct.unpack(">I", raw_len)[0]
    data = _recv_exact(sock, length)
    if data is None:
        return None
    return data.decode("utf-8")


def _recv_exact(sock, n: int) -> bytes | None:
    """Đọc đúng n byte từ sock; trả về None nếu kết nối đóng."""
    buf = b""
    while len(buf) < n:
        try:
            chunk = sock.recv(n - len(buf))
        except OSError:
            return None
        if not chunk:
            return None
        buf += chunk
    return buf


# Khóa đồng bộ màn hình console để tin nhắn đến không làm vỡ dòng đang gõ
console_lock = threading.Lock()


def safe_print(message: str):
    """In ra console an toàn (dùng khi chưa tích hợp prompt_toolkit)."""
    with console_lock:
        print(f"\r{message}")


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
        self._store: dict[str, _PeerMessages] = {}
        self._lock = threading.Lock()

    def add_message(self, peer_name: str, text: str, is_unread: bool = True):
        with self._lock:
            if peer_name not in self._store:
                self._store[peer_name] = _PeerMessages()
            entry = self._store[peer_name]
            entry.messages.append(text)
            if is_unread:
                entry.unread += 1

    def get_messages(self, peer_name: str) -> list[str]:
        """Lấy danh sách tin nhắn và đánh dấu đã đọc."""
        with self._lock:
            if peer_name not in self._store:
                return []
            entry = self._store[peer_name]
            entry.unread = 0
            return list(entry.messages)

    def get_unread_count(self, peer_name: str) -> int:
        with self._lock:
            return self._store.get(peer_name, _PeerMessages()).unread

    def mark_read(self, peer_name: str):
        with self._lock:
            if peer_name in self._store:
                self._store[peer_name].unread = 0


class PeerManager:
    """Quản lý danh sách người dùng online (an toàn đa luồng)."""
    def __init__(self):
        self._peers: dict[str, Peer] = {}
        self._lock = threading.Lock()

    def update_peer(self, username: str, ip: str, tcp_port: int, status: str = "online"):
        with self._lock:
            self._peers[username] = Peer(username, ip, tcp_port, time.time(), status)

    def remove_peer(self, username: str):
        with self._lock:
            self._peers.pop(username, None)

    def remove_expired_peers(self) -> list[str]:
        """Xóa peer timeout; trả về danh sách tên đã xóa."""
        now = time.time()
        with self._lock:
            expired = [u for u, p in self._peers.items() if now - p.last_seen > PEER_TIMEOUT]
            for u in expired:
                del self._peers[u]
        return expired

    def get_peer(self, username: str) -> Peer | None:
        with self._lock:
            return self._peers.get(username)

    def list_peers(self) -> list[Peer]:
        with self._lock:
            return list(self._peers.values())

    def set_status(self, username: str, status: str):
        with self._lock:
            if username in self._peers:
                self._peers[username].status = status


os.makedirs(DOWNLOAD_DIR, exist_ok=True)
