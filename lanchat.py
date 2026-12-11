"""
lanchat.py — Điểm khởi động chính của ứng dụng LAN Chat P2P.

Cách chạy:
    python lanchat.py --name <tên>
    python lanchat.py --name <tên> --port <cổng_TCP> --bcast <địa_chỉ_broadcast>

Ví dụ test trên 1 máy:
    python lanchat.py --name Alice --port 5001 --bcast 127.255.255.255
    python lanchat.py --name Bob   --port 5002 --bcast 127.255.255.255
"""

import argparse  #lib: đọc tham số dòng lệnh vào file
import shutil  #lib: hỏi size terminal
import threading  #lib: làm việc với luồng
from contextlib import nullcontext

from common import PeerManager, MessageStore, safe_print #module: Rule for all
import discovery  #module: UDP
import tcp_chat  #module: Chat
import file_transfer  #module: File

# Import prompt_toolkit xem đc ko
try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.patch_stdout import patch_stdout
    HAS_PROMPT_TOOLKIT = True
except ImportError:
    HAS_PROMPT_TOOLKIT = False

# ---------------------------------------------------------------------------
# Trạng thái phiên chat
# ---------------------------------------------------------------------------
_peer_manager: PeerManager|None = None
_message_store: MessageStore|None = None
_my_name: str = ""
_status_ref: list = ["online"]          # dùng chung với discovery

# Ghi nhớ thứ tự vừa hiện trên /list để /chat 1 chọn đúng người.
_listed_names: list[str] = []

def _get_peer_by_name_or_number(query: str):
    """Tìm Peer theo tên hoặc số thứ tự (1-based) trong /list."""
    query = query.strip()

    if query.isascii() and query.isdigit():
        number = int(query)
        if 1 <= number <= len(_listed_names):
            name = _listed_names[number - 1]
            return _peer_manager.get_peer(name)
        return None

    return _peer_manager.get_peer(query)


def _on_peer_event(event: str, peer_name: str):
    """Callback khi discovery phát hiện peer online/offline."""
    if event == "online":
        _display(f"[LAN] {peer_name} vừa online.")
    elif event == "offline":
        _display(f"[LAN] {peer_name} đã offline.")


def _display(msg: str):
    """Hiển thị thông báo qua safe_print."""
    safe_print(msg)


def _show_panel(text: str):
    """Hàm in ra có thẩm mỹ: ==== \"\\n\" Text \"\\n\" ===="""
    rule = "=" * min(52, shutil.get_terminal_size().columns)
    _display(f"\n{rule}\n{text}\n{rule}\n")


# ---------------------------------------------------------------------------
# Xử lý lệnh
# ---------------------------------------------------------------------------

def cmd_list():
    """Hiện các peer mà discovery đang nhìn thấy."""
    peers = sorted(_peer_manager.list_peers(), key=lambda p: p.username.casefold())  # sort list ko care tới Upper - Lower
    _listed_names.clear()  # xóa thứ tự đánh số

    if not peers:
        _show_panel("Peers · 0 người\n\nChưa tìm thấy ai trong mạng LAN.")
        return

    rows = [f"Peers · {len(peers)} người", ""]
    # nhớ số cho /chat 1 or 2 or ...
    for number, peer in enumerate(peers, start=1):
        _listed_names.append(peer.username)
        unread = _message_store.get_unread_count(peer.username)
        unread_text = "?" if unread is None else str(unread)
        # tinh chỉnh để giao diện đẹp hơn
        rows.extend([
            f"[{number:02d}]  {peer.username} · {peer.status}",
            f"      {peer.ip}:{peer.tcp_port} · Chưa đọc: {unread_text}",
            "",
        ])
    rows.append("Gõ /chat 1 để mở chat với người đầu tiên.")
    # Ghép các dòng thành một khung danh sách.
    _show_panel("\n".join(rows))


def cmd_chat(query: str):
    """Mở cuộc trò chuyện với một peer."""

    peer = _get_peer_by_name_or_number(query)
    name = peer.username if peer else query.strip()
    if peer is None and tcp_chat.get_active_conn(name) is None:
        _display("Chưa tìm thấy người này. Gõ /list để xem lại.")
        return

    if not tcp_chat.open_chat(peer.ip if peer else None, peer.tcp_port if peer else None, name):
        _display(f"Không kết nối được tới {name}.")
        return
    _show_panel(f"Chat · {_my_name} → {name}\nEnter để gửi · /leave để về Home")

    # Theo khung common.py, get_messages() cũng đánh dấu đã đọc.
    unread = _message_store.get_unread_count(name)
    if unread:
        _display(f"{unread} tin chưa đọc:")
        for line in _message_store.get_messages(name)[-unread:]:
            _display(line)


def cmd_leave():
    """Trở về Home, vẫn tiếp tục nhận thông báo."""

    peer_name = tcp_chat.current_chat()
    if peer_name is None:
        _display("Bạn đang ở Home.")
        return

    tcp_chat.close_conn(peer_name)
    _show_panel("Home\n/list để xem ai online · /help để xem lệnh")


def cmd_send_file(filepath: str):
    """Gửi file cho người đang chat."""
    peer_name = tcp_chat.current_chat()
    if peer_name is None:
        _display("Hãy mở cuộc trò chuyện bằng /chat trước.")
        return

    peer = _peer_manager.get_peer(peer_name)
    if peer is None:
        _display(f"{peer_name} đang offline.")
        return

    file_transfer.send_file(
        peer.ip, peer.tcp_port, _my_name, peer.username, filepath
    )


def cmd_status(new_status: str):
    """Đổi trạng thái được phát trong gói HELLO kế tiếp."""
    new_status = new_status.strip().lower()
    if new_status not in ("online", "away"):
        _display("Cách dùng: /status online hoặc /status away")
        return

    _status_ref[0] = new_status
    _display(f"Trạng thái của bạn: {new_status}")


def cmd_help():
    _show_panel(
        "\n"
        "/list                      Xem những người trong LAN\n"
        "/chat <name|number>        Mở cuộc trò chuyện\n"
        "/leave                     Trở về Home\n"
        "/send <path>               Gửi file cho người đang chat\n"
        "/status online             Đặt trạng thái online\n"
        "/status away               Đặt trạng thái away\n"
        "/help                      Xem các lệnh\n"
        "/quit                      Thoát chương trình\n"
        "\n Khi đang chat, gõ nội dung rồi nhấn Enter để gửi."
    )


def _send_chat_message(text: str):
    """Gửi qua TCP rồi lưu tin gửi thành công vào lịch sử."""
    peer_name = tcp_chat.current_chat()  # lấy tên peer
    if peer_name is None:
        _display("Bạn đang ở Home. Gõ /list rồi /chat <tên> để nhắn tin.")
        return

    peer = _peer_manager.get_peer(peer_name)  # lấy thông tin từ list user --> IP, TCP port

    # Chỉ lưu tin vào lịch sử nếu gửi thành công.
    sent = tcp_chat.send_message(
        peer.ip if peer else None, peer.tcp_port if peer else None, _my_name, peer_name, text
    )
    if sent:
        _message_store.add_message(
            peer_name, f"{_my_name} → {peer_name} > {text}", is_unread=False
        )
    else:
        _display(f"Gửi tin nhắn cho {peer_name} thất bại.")


def _process_command(cmd: str) -> bool:
    """Trả về True để tiếp tục nhập, False để thoát."""
    line = cmd.strip()
    if not line:  # "" --> Nhấn Enter --> Loop tiếp
        return True

    if not line.startswith("/"):  # Dòng chữ thường được gửi vào cuộc chat hiện tại.
        _send_chat_message(line)
        return True

    # Tách một lần để giữ nguyên đường dẫn hoặc tên có khoảng trắng.
    parts = line.split(maxsplit=1)
    command = parts[0].lower()
    argument = parts[1] if len(parts) == 2 else ""

    # Xử lý lệnh
    if command == "/quit":
        return False
    elif command == "/list":
        cmd_list()
    elif command == "/chat":
        if argument:
            cmd_chat(argument)
        else:
            _display("Cách dùng: /chat <tên hoặc số trên /list>")
    elif command == "/leave":
        cmd_leave()
    elif command == "/send":
        filepath = argument.strip('"')
        if filepath:
            cmd_send_file(filepath)
        else:
            _display('Cách dùng: /send "D:\\Tai lieu\\bai tap.pdf"')
    elif command == "/status":
        cmd_status(argument)
    elif command == "/help":
        cmd_help()
    else:
        _display("Lệnh chưa hợp lệ. Gõ /help để xem các lệnh.")

    return True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _input_prompt():
    """Hàm này để tạo cái \"xxx >\" Cho mỗi line để biết đang làm gì"""
    peer = tcp_chat.current_chat()  # coi đang chat vs ai --> show: Me -> [Peer]
    return f"{_my_name} → {peer} > " if peer else "Home > "

def main():
    global _my_name, _peer_manager, _message_store
    # Cập nhật tên của mình, danh bạ và kho tin dùng chung.

    parser = argparse.ArgumentParser(description="Chat trong mạng LAN")  # tạo bộ đọc lệnh
    parser.add_argument("--name", required=True, help="Tên hiển thị")  # thêm args.name
    parser.add_argument("--port", type=int, default=5001, help="Cổng TCP")  # thêm args.port
    parser.add_argument("--bcast", default=None, help="Địa chỉ đích UDP (mặc định tự tính từ Wi-Fi)")  # thêm args.bcast
    args = parser.parse_args()  # dán nội dung lệnh --> args thông qua format [parser]

    _my_name = args.name.strip()  # clean name --> _my_name toàn cục

    # check name valid ? [!number & !"|" & !""]
    if not _my_name or "|" in _my_name or _my_name.isdecimal():
        parser.error("--name cần có nội dung, không chứa \"|\" và không chỉ gồm số.")

    # check port valid ? [1;65535]
    if not 1 <= args.port <= 65535:
        parser.error("--port phải nằm trong khoảng 1 đến 65535.")

    # prepare data dùng chung
    _peer_manager = PeerManager()  # [list user: IP, TCP port, status]
    _message_store = MessageStore()  # Lưu lịch sử hội thoại và số tin chưa đọc.
    stop_event = threading.Event()  # [tạo công tắc cho /quit] --> dừng all
    workers = []  # list giữ các luồng UDP
    tcp_server = None  # luồng lắng nghe TCP (chưa tạo)

    try:
        # turn on TCP
        tcp_chat.init_tcp(_message_store, _display, _my_name)  # Cung cấp kho tin, hàm hiển thị và tên người gửi cho module TCP.
        tcp_server = tcp_chat.start_tcp_server(args.port, file_transfer.receive_file, stop_event)  # Luồng TCP dùng receive_file để xử lý file đến.

        # turn on UDP
        workers = discovery.start_discovery(
            # name + TCP port --> máy khác biết
            username=_my_name,
            tcp_port=args.port,

            peer_manager=_peer_manager,  # list update
            stop_event=stop_event,  # công tắc
            status_ref=_status_ref,  # đọc status
            broadcast_addr=args.bcast,  # dùng bcast (nếu có)
            on_peer_event=_on_peer_event,  # online/offline
            # ko có route
        )

        # Custom In-out
        session = PromptSession() if HAS_PROMPT_TOOLKIT else None  # chọn cách đọc keyboard
        output_context = patch_stdout() if session is not None else nullcontext()  # chọn cách hiển thị announce

        with output_context:
            _show_panel(f"Home · Xin chào {_my_name}\n/list để xem ai online · /help để xem lệnh")
            while True:  # loop cho command (Ex: /help, /quit, ...)
                line = session.prompt(_input_prompt) if session is not None else input(_input_prompt())
                if not _process_command(line):
                    break
    # Kết thúc vòng nhập khi nhận Ctrl+C hoặc EOF.
    except (KeyboardInterrupt, EOFError):
        pass
    # xử lý lỗi mạng
    except OSError as error:
        _display(f"Network Error: {error}")
    finally:
        # báo dừng (set) rồi chờ các luồng (join)
        stop_event.set()
        if tcp_server is not None:
            tcp_server.join(timeout=1)
        for worker in workers:
            worker.join(timeout=1)
        # Gửi BYE để các peer có thể cập nhật danh sách ngay.
        if workers:
            try:
                discovery.send_bye(_my_name, args.bcast, peers=_peer_manager.list_peers())
            except OSError as error:
                _display(f"Gửi BYE thất bại: {error}")

        _show_panel(f"Đã thoát LAN Chat · Hẹn gặp lại, {_my_name}!")

if __name__ == "__main__":  # chạy trực tiếp lanchat --> chạy main()
    main()
