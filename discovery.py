import threading
from common import PeerManager, safe_print


def start_discovery(username: str, tcp_port: int, peer_manager: PeerManager, stop_event: threading.Event):
    """
    Khởi chạy các luồng UDP:
    1. Announcer: định kỳ broadcast gói tin ALIVE kèm username và tcp_port.
    2. Listener: lắng nghe gói tin UDP và cập nhật vào peer_manager.
    3. Cleaner: định kỳ gọi peer_manager.remove_expired_peers().
    """
    # TODO (Người 1): Thay thế đoạn giả lập dưới đây bằng code UDP socket thật
    peer_manager.update_peer("ban_test_ao", "127.0.0.1", 5002)
    safe_print(f"[UDP-STUB] Đã bật chế độ tìm bạn cho '{username}' (TCP port: {tcp_port})")


def send_bye(username: str):
    """Gửi gói tin UDP BYE báo thoát chương trình."""
    # TODO (Người 1): Broadcast gói tin BYE|<username>
    pass