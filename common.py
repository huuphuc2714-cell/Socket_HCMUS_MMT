import os
import struct
import threading
import time
from dataclasses import dataclass, field
from collections import deque

UDP_PORT = 9999           
BROADCAST_INTERVAL = 3    
PEER_TIMEOUT = 10         
CHUNK_SIZE = 4096         
DOWNLOAD_DIR = "downloads"

UDP_HELLO = "HELLO"
UDP_BYE   = "BYE"

TCP_MSG  = "MSG"
TCP_FILE = "FILE"
TCP_BYE  = "BYE"

def tcp_send_frame(sock, payload: str):
    """Đóng gói payload (str) thành frame có 4-byte length header và gửi qua sock."""
    data = payload.encode("utf-8")
    header = struct.pack("!I", len(data))
    sock.sendall(header + data)

def tcp_recv_frame(sock) -> str | None:
    """Đọc 1 frame hoàn chỉnh từ sock, trả về payload str hoặc None nếu kết nối đóng."""
    header = _recv_exact(sock, 4)
    if header is None:
        return None

    (length,) = struct.unpack("!I", header)

    data = _recv_exact(sock, length)
    if data is None:
        return None
    
    return data.decode("utf-8")

def _recv_exact(sock, n: int) -> bytes | None:
    """Đọc đúng n byte từ sock; trả về None nếu kết nối đóng."""
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf

console_lock = threading.Lock()

def safe_print(message: str):
    """In ra console an toàn (dùng khi chưa tích hợp prompt_toolkit)."""
    with console_lock:
        print(message, flush=True)

@dataclass
class Peer:
    username: str
    ip: str
    tcp_port: int
    last_seen: float = 0.0
    status: str = "online"   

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

            if is_unread :
                entry.unread += 1 

    def get_messages(self, peer_name: str) -> list[str]:
        """Lấy danh sách tin nhắn và đánh dấu đã đọc."""
        with self._lock :
            if peer_name not in self._store:
                return []
            entry = self._store[peer_name]

            entry.unread = 0 
            return list(entry.messages)

    def get_unread_count(self, peer_name: str) -> int:
        with self._lock:
            if peer_name not in self._store:
                return 0 
            entry = self._store[peer_name]
            return entry.unread

    def mark_read(self, peer_name: str):
        with self._lock :
            if peer_name in self._store:  
                entry = self._store[peer_name]
                entry.unread = 0 
            
class PeerManager:
    """Quản lý danh sách người dùng online (an toàn đa luồng)."""
    def __init__(self):
        self._peers: dict[str, Peer] = {}
        self._lock = threading.Lock()

    def update_peer(self, username: str, ip: str, tcp_port: int, status: str = "online"):
        with self._lock:
            is_new = username not in self._peers
            self._peers[username] = Peer(
                username = username, 
                ip = ip,
                tcp_port = tcp_port,
                last_seen = time.time(),
                status = status
            )
            return is_new 

    def remove_peer(self, username: str):
        with self._lock:
            if username in self._peers:
                del self._peers[username]
                return True
            
            return False 
                
    def remove_expired_peers(self) -> list[str]:
        """Xóa peer timeout; trả về danh sách tên đã xóa."""
        with self._lock:
            del_list = []
            now = time.time()

            for key in self._peers: 
                if now - self._peers[key].last_seen > PEER_TIMEOUT:    
                    del_list.append(key)

            for user in del_list:
                self._peers.pop(user)

            return del_list 

    def get_peer(self, username: str) -> Peer | None:
        with self._lock:
            if username not in self._peers: 
                return None
            
            return self._peers[username]

    def list_peers(self) -> list[Peer]:
        with self._lock:
            return list(self._peers.values())

    def set_status(self, username: str, status: str):
        with self._lock:
            if username in self._peers:
                self._peers[username].status = status 

os.makedirs(DOWNLOAD_DIR, exist_ok=True)