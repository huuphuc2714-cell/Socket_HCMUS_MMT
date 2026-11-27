# LAN Chat P2P

Ứng dụng chat ngang hàng (P2P) qua mạng LAN sử dụng UDP Discovery và TCP Chat.

## Yêu cầu

- Python 3.10+
- Thư viện bên ngoài: `prompt_toolkit`

## Cài đặt

```bash
pip install -r requirements.txt
```

## Cách chạy

### Nhiều máy trong LAN

```bash
python lanchat.py --name <Tên_của_bạn>
# Ví dụ:
python lanchat.py --name Alice
python lanchat.py --name Bob --port 5002
```

### Test trên 1 máy (không có mạng LAN)

Mở nhiều terminal, dùng địa chỉ broadcast loopback `127.255.255.255`:

```bash
# Terminal 1
python lanchat.py --name Alice --port 5001 --bcast 127.255.255.255

# Terminal 2
python lanchat.py --name Bob --port 5002 --bcast 127.255.255.255
```

### Tham số dòng lệnh

| Tham số | Mặc định | Mô tả |
|---------|----------|-------|
| `--name` | *(bắt buộc)* | Tên hiển thị của bạn |
| `--port` | `5001` | Cổng TCP lắng nghe |
| `--bcast` | `255.255.255.255` | Địa chỉ UDP broadcast |

## Các lệnh

| Lệnh | Mô tả |
|------|-------|
| `/list` | Xem danh sách người đang online (kèm trạng thái & số tin chưa đọc) |
| `/chat <tên\|số>` | Mở phiên chat với peer (tên hoặc số thứ tự trong `/list`) |
| `/leave` | Rời phiên chat hiện tại, trở về sảnh chính |
| `/send <đường_dẫn>` | Gửi file cho peer đang trong phiên chat |
| `/status <online\|away>` | Đổi trạng thái của bản thân |
| `/help` | Hiện hướng dẫn lệnh |
| `/quit` | Thoát chương trình (gửi BYE, dọn dẹp luồng) |

> Khi đang trong phiên chat (`/chat`), gõ văn bản bình thường để gửi tin nhắn.

## Cấu trúc dự án

```
p2p-chat/
├── .gitignore          # Bỏ qua __pycache__, .vscode, file tải về
├── requirements.txt    # Thư viện: prompt_toolkit
├── README.md           # Hướng dẫn này
├── common.py           # Hằng số giao thức, Peer, PeerManager, MessageStore, TCP framing
├── discovery.py        # UDP Announcer + Listener (HELLO/BYE, SO_REUSEADDR)
├── tcp_chat.py         # TCP Server lâu dài, phân loại gói MSG/FILE/BYE, quản lý unread
├── file_transfer.py    # Gửi/nhận file (luồng nền, tiến độ %, xử lý đứt kết nối)
├── lanchat.py          # Điểm khởi động: argparse, prompt_toolkit, 7 lệnh CLI
└── downloads/
    └── .gitkeep        # Giữ thư mục rỗng trên GitHub
```

## Giao thức

### UDP (port 9999)

| Loại | Định dạng payload |
|------|-------------------|
| Báo danh | `HELLO\|<name>\|<tcp_port>\|<status>` |
| Thoát | `BYE\|<name>` |

### TCP Framing

Mỗi gói tin gồm **4-byte length header** (big-endian uint32) + **payload UTF-8**:

| Loại | Định dạng payload |
|------|-------------------|
| Tin nhắn | `MSG\|<sender>\|<text>` |
| Header file | `FILE\|<sender>\|<filename>\|<filesize>` |
| Đóng kết nối | `BYE\|<sender>` |

## Phân chia công việc

| Người | File phụ trách |
|-------|---------------|
| Người 1 | `discovery.py`, `lanchat.py` |
| Người 2 | `tcp_chat.py` |
| Người 3 | `file_transfer.py`, `common.py`, `README.md`, GitHub, Wireshark |
