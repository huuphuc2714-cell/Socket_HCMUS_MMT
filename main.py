import threading
from common import PeerManager, safe_print
import discovery
import tcp_chat
import file_transfer


def handle_incoming_message(sender: str, text: str):
    safe_print(f"[{sender}]: {text}")


def print_help():
    print("Các lệnh hỗ trợ:")
    print("  /list                       - Xem danh sách người đang online")
    print("  /chat <tên> <nội_dung>      - Gửi tin nhắn")
    print("  /send <tên> <đường_dẫn>     - Gửi file")
    print("  /exit                       - Thoát chương trình")


def main():
    username = input("Nhập tên hiển thị của bạn: ").strip()
    tcp_port = int(input("Nhập cổng TCP muốn lắng nghe (vd: 5001): ").strip())

    peer_manager = PeerManager()
    stop_event = threading.Event()

    # Khởi chạy các dịch vụ chạy ngầm
    discovery.start_discovery(username, tcp_port, peer_manager, stop_event)
    tcp_chat.start_tcp_server(
        tcp_port=tcp_port,
        on_message=handle_incoming_message,
        on_file_conn=file_transfer.receive_file,
        stop_event=stop_event,
    )

    print_help()

    try:
        while True:
            cmd = input("> ").strip()
            if not cmd:
                continue

            if cmd == "/list":
                peers = peer_manager.list_peers()
                if not peers:
                    print("Chưa có ai online.")
                for p in peers:
                    print(f" - {p.username} ({p.ip}:{p.tcp_port})")

            elif cmd.startswith("/chat "):
                parts = cmd.split(" ", 2)
                if len(parts) < 3:
                    print("Cú pháp: /chat <tên> <nội_dung>")
                    continue
                target, text = parts[1], parts[2]
                peer = peer_manager.get_peer(target)
                if not peer:
                    print(f"Không tìm thấy '{target}' trong danh sách online.")
                    continue
                tcp_chat.send_message(peer.ip, peer.tcp_port, username, text)

            elif cmd.startswith("/send "):
                parts = cmd.split(" ", 2)
                if len(parts) < 3:
                    print("Cú pháp: /send <tên> <đường_dẫn_file>")
                    continue
                target, filepath = parts[1], parts[2].strip('"')
                peer = peer_manager.get_peer(target)
                if not peer:
                    print(f"Không tìm thấy '{target}' trong danh sách online.")
                    continue
                file_transfer.send_file(peer.ip, peer.tcp_port, username, filepath)

            elif cmd == "/exit":
                break
            else:
                print("Lệnh không hợp lệ. Gõ /list, /chat, /send hoặc /exit.")
    finally:
        stop_event.set()
        discovery.send_bye(username)
        print("Đã thoát chương trình.")


if __name__ == "__main__":
    main()