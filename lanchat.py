"""
lanchat.py — Điểm khởi động chính của ứng dụng LAN Chat P2P.

Cách chạy:
    python lanchat.py --name <tên>
    python lanchat.py --name <tên> --port <cổng_TCP> --bcast <địa_chỉ_broadcast>

Ví dụ test trên 1 máy:
    python lanchat.py --name Alice --port 5001 --bcast 127.255.255.255
    python lanchat.py --name Bob   --port 5002 --bcast 127.255.255.255
"""

import argparse
import threading

from common import PeerManager, MessageStore, safe_print
import discovery
import tcp_chat
import file_transfer

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.patch_stdout import patch_stdout
    HAS_PROMPT_TOOLKIT = True
except ImportError:
    HAS_PROMPT_TOOLKIT = False


# ---------------------------------------------------------------------------
# Trạng thái phiên chat
# ---------------------------------------------------------------------------
_current_peer_name: str | None = None   # None = ở sảnh chính
_peer_manager: PeerManager | None = None
_message_store: MessageStore | None = None
_my_name: str = ""
_status_ref: list = ["online"]          # dùng chung với discovery
_broadcast_addr: str = "255.255.255.255"


def _get_peer_by_name_or_number(query: str):
    """Tìm Peer theo tên hoặc số thứ tự (1-based) trong /list."""
    # TODO: Tìm peer theo chỉ số 1-based nếu query là số, ngược lại tìm theo tên
    pass


def _on_peer_event(event: str, peer_name: str):
    """Callback khi discovery phát hiện peer online/offline."""
    # TODO: Thông báo peer online/offline ra màn hình
    pass


def _display(msg: str):
    """Hàm hiển thị tin nhắn (thay thế bằng prompt_toolkit nếu có)."""
    # TODO: Hiển thị tin nhắn an toàn lên giao diện
    pass


# ---------------------------------------------------------------------------
# Xử lý lệnh
# ---------------------------------------------------------------------------

def cmd_list():
    # TODO: Hiển thị danh sách các peer đang online kèm trạng thái và số tin unread
    pass


def cmd_chat(query: str):
    # TODO: Mở phiên chat với peer, đặt _current_peer_name và in lịch sử tin nhắn unread
    pass


def cmd_leave():
    # TODO: Rời phiên chat hiện tại về sảnh chính
    pass


def cmd_send_file(filepath: str):
    # TODO: Gửi file cho peer đang trong phiên chat hiện tại
    pass


def cmd_status(new_status: str):
    # TODO: Đổi trạng thái bản thân ("online" | "away")
    pass


def cmd_help():
    # TODO: In hướng dẫn các lệnh hỗ trợ
    pass


def _send_chat_message(text: str):
    """Gửi tin nhắn cho peer đang trong phiên chat."""
    # TODO: Gửi tin nhắn TCP tới _current_peer_name và lưu vào _message_store
    pass


def _process_command(cmd: str) -> bool:
    """Xử lý 1 dòng lệnh. Trả về False nếu cần thoát."""
    # TODO: Phân tích lệnh (/list, /chat, /leave, /send, /status, /help, /quit hoặc tin nhắn thường)
    pass


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    # TODO: Parse tham số (--name, --port, --bcast), khởi tạo server TCP, UDP discovery và vòng lặp nhập lệnh
    pass


if __name__ == "__main__":
    main()
