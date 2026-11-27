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
    peers = _peer_manager.list_peers()
    if query.isdigit():
        idx = int(query) - 1
        if 0 <= idx < len(peers):
            return peers[idx]
        return None
    return _peer_manager.get_peer(query)


def _on_peer_event(event: str, peer_name: str):
    """Callback khi discovery phát hiện peer online/offline."""
    if event == "online":
        safe_print(f"[+] {peer_name} vừa online")
    else:
        safe_print(f"[-] {peer_name} đã offline")


def _display(msg: str):
    """Hàm hiển thị tin nhắn (thay thế bằng prompt_toolkit nếu có)."""
    safe_print(msg)


# ---------------------------------------------------------------------------
# Xử lý lệnh
# ---------------------------------------------------------------------------

def cmd_list():
    peers = _peer_manager.list_peers()
    if not peers:
        print("Chưa có ai online.")
        return
    print(f"{'#':<4} {'Tên':<16} {'IP:Port':<22} {'Trạng thái':<10} Unread")
    print("-" * 60)
    for i, p in enumerate(peers, 1):
        unread = _message_store.get_unread_count(p.username)
        unread_str = f"[{unread}]" if unread > 0 else ""
        print(f"{i:<4} {p.username:<16} {p.ip+':'+str(p.tcp_port):<22} {p.status:<10} {unread_str}")


def cmd_chat(query: str):
    global _current_peer_name
    peer = _get_peer_by_name_or_number(query)
    if not peer:
        print(f"Không tìm thấy '{query}' trong danh sách online.")
        return
    _current_peer_name = peer.username
    tcp_chat.set_current_chat(peer.username)
    # In toàn bộ tin nhắn unread khi vừa mở phiên
    messages = _message_store.get_messages(peer.username)
    if messages:
        print(f"--- Lịch sử với {peer.username} ---")
        for m in messages:
            print(m)
        print("--- Hết lịch sử ---")
    else:
        print(f"--- Bắt đầu chat với {peer.username} ---")
    print("(Gõ tin nhắn để gửi | /send <file> để gửi file | /leave để thoát phiên)")


def cmd_leave():
    global _current_peer_name
    if _current_peer_name is None:
        print("Bạn đang ở sảnh chính, không có phiên nào để thoát.")
        return
    print(f"--- Rời phiên chat với {_current_peer_name} ---")
    _current_peer_name = None
    tcp_chat.set_current_chat(None)


def cmd_send_file(filepath: str):
    if _current_peer_name is None:
        print("Dùng /send trong phiên chat. Hãy dùng /chat <tên> trước.")
        return
    peer = _peer_manager.get_peer(_current_peer_name)
    if not peer:
        print(f"Không tìm thấy peer '{_current_peer_name}'.")
        return
    file_transfer.send_file(peer.ip, peer.tcp_port, _my_name, peer.username, filepath.strip('"'))


def cmd_status(new_status: str):
    new_status = new_status.lower()
    if new_status not in ("online", "away"):
        print("Trạng thái hợp lệ: online | away")
        return
    _status_ref[0] = new_status
    print(f"Đã đổi trạng thái thành: {new_status}")


def cmd_help():
    print("""
Các lệnh hỗ trợ:
  /list                   - Xem danh sách người đang online (kèm trạng thái & unread)
  /chat <tên|số>          - Mở phiên chat với peer (theo tên hoặc số thứ tự /list)
  /leave                  - Rời phiên chat hiện tại về sảnh chính
  /send <đường_dẫn>       - Gửi file cho người đang trong phiên chat
  /status <online|away>   - Đổi trạng thái của bản thân
  /help                   - Hiện hướng dẫn lệnh
  /quit                   - Thoát chương trình
""")


def _send_chat_message(text: str):
    """Gửi tin nhắn cho peer đang trong phiên chat."""
    peer = _peer_manager.get_peer(_current_peer_name)
    if not peer:
        print(f"Peer '{_current_peer_name}' không còn online.")
        return
    ok = tcp_chat.send_message(peer.ip, peer.tcp_port, _my_name, peer.username, text)
    if ok:
        # Lưu tin nhắn của mình vào MessageStore (không phải unread)
        _message_store.add_message(peer.username, f"[Tôi]: {text}", is_unread=False)


def _process_command(cmd: str) -> bool:
    """Xử lý 1 dòng lệnh. Trả về False nếu cần thoát."""
    cmd = cmd.strip()
    if not cmd:
        return True

    # --- Trong phiên chat: tin nhắn thường hoặc lệnh phiên ---
    if _current_peer_name is not None:
        if cmd.startswith("/send "):
            cmd_send_file(cmd[6:])
        elif cmd == "/leave":
            cmd_leave()
        elif cmd == "/list":
            cmd_list()
        elif cmd == "/help":
            cmd_help()
        elif cmd == "/quit":
            return False
        elif cmd.startswith("/"):
            print("Trong phiên chat chỉ hỗ trợ: /send, /leave, /list, /help, /quit")
        else:
            _send_chat_message(cmd)
        return True

    # --- Ở sảnh chính ---
    if cmd == "/list":
        cmd_list()
    elif cmd.startswith("/chat "):
        cmd_chat(cmd[6:].strip())
    elif cmd.startswith("/send "):
        print("Dùng /chat <tên> trước để vào phiên chat rồi mới dùng /send.")
    elif cmd.startswith("/status "):
        cmd_status(cmd[8:].strip())
    elif cmd == "/help":
        cmd_help()
    elif cmd == "/quit":
        return False
    else:
        print(f"Lệnh không hợp lệ: '{cmd}'. Gõ /help để xem hướng dẫn.")

    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    global _peer_manager, _message_store, _my_name, _broadcast_addr

    parser = argparse.ArgumentParser(description="LAN Chat P2P")
    parser.add_argument("--name",  required=True, help="Tên hiển thị của bạn")
    parser.add_argument("--port",  type=int, default=5001, help="Cổng TCP lắng nghe (mặc định 5001)")
    parser.add_argument("--bcast", default="255.255.255.255",
                        help="Địa chỉ broadcast (dùng 127.255.255.255 khi test 1 máy)")
    args = parser.parse_args()

    _my_name = args.name
    tcp_port = args.port
    _broadcast_addr = args.bcast

    _peer_manager = PeerManager()
    _message_store = MessageStore()
    stop_event = threading.Event()

    # Khởi tạo tcp_chat với MessageStore và hàm hiển thị
    tcp_chat.init_tcp(_message_store, _display)

    # Khởi chạy TCP server
    tcp_chat.start_tcp_server(
        tcp_port=tcp_port,
        on_file_conn=file_transfer.receive_file,
        stop_event=stop_event,
    )

    # Khởi chạy UDP discovery
    discovery.start_discovery(
        username=_my_name,
        tcp_port=tcp_port,
        peer_manager=_peer_manager,
        stop_event=stop_event,
        status_ref=_status_ref,
        broadcast_addr=_broadcast_addr,
        on_peer_event=_on_peer_event,
    )

    cmd_help()
    print(f"Xin chào, {_my_name}! Đang lắng nghe TCP tại cổng {tcp_port}.\n")

    # --- Vòng lặp nhập lệnh ---
    try:
        if HAS_PROMPT_TOOLKIT:
            session = PromptSession()
            with patch_stdout():
                while True:
                    prompt_str = f"[{_current_peer_name or 'sảnh'}]> " if _current_peer_name else "> "
                    try:
                        line = session.prompt(prompt_str)
                    except (EOFError, KeyboardInterrupt):
                        break
                    if not _process_command(line):
                        break
        else:
            while True:
                prompt_str = f"[{_current_peer_name}]> " if _current_peer_name else "> "
                try:
                    line = input(prompt_str)
                except (EOFError, KeyboardInterrupt):
                    break
                if not _process_command(line):
                    break
    finally:
        stop_event.set()
        discovery.send_bye(_my_name, _broadcast_addr)
        print("\nĐã thoát chương trình.")


if __name__ == "__main__":
    main()
