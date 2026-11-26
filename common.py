import os
import threading
import time
from dataclasses import dataclass

# --- CẤU HÌNH MẠNG ---
UDP_PORT = 50000          # Cổng cố định dùng cho UDP Discovery
BROADCAST_INTERVAL = 3    # Giây: chu kỳ gửi gói tin báo danh
PEER_TIMEOUT = 10         # Giây: quá thời gian này không thấy phản hồi sẽ xóa khỏi danh sách
CHUNK_SIZE = 4096         # Byte: kích thước mỗi mảnh khi truyền file (4KB)
DOWNLOAD_DIR = "downloads"

# Khóa đồng bộ màn hình console để tin nhắn đến không làm vỡ dòng đang gõ
console_lock = threading.Lock()


def safe_print(message: str):
    with console_lock:
        print(f"\r{message}\n> ", end="", flush=True)


@dataclass
class Peer:
    username: str
    ip: str
    tcp_port: int
    last_seen: float = 0.0


class PeerManager:
    """Quản lý danh sách người dùng online (an toàn đa luồng)."""
    def __init__(self):
        self._peers: dict[str, Peer] = {}
        self._lock = threading.Lock()

    def update_peer(self, username: str, ip: str, tcp_port: int):
        with self._lock:
            self._peers[username] = Peer(username, ip, tcp_port, time.time())

    def remove_peer(self, username: str):
        with self._lock:
            self._peers.pop(username, None)

    def remove_expired_peers(self):
        now = time.time()
        with self._lock:
            expired = [u for u, p in self._peers.items() if now - p.last_seen > PEER_TIMEOUT]
            for u in expired:
                del self._peers[u]

    def get_peer(self, username: str) -> Peer | None:
        with self._lock:
            return self._peers.get(username)

    def list_peers(self) -> list[Peer]:
        with self._lock:
            return list(self._peers.values())


os.makedirs(DOWNLOAD_DIR, exist_ok=True)