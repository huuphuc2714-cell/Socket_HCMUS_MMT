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

Có **7 lệnh bắt đầu bằng `/`** và **1 thao tác nhập văn bản thường** để gửi tin nhắn:

| # | Lệnh / Thao tác | Ngữ cảnh | Mô tả |
|---|-----------------|----------|-------|
| 1 | `/list` | Mọi nơi | Xem danh sách peer đang online (kèm trạng thái & số tin chưa đọc) |
| 2 | `/chat <tên\|số>` | Sảnh chính | Mở phiên chat với peer (theo tên hoặc số thứ tự trong `/list`) |
| 3 | `/leave` | Trong phiên chat | Rời phiên chat, trở về sảnh chính |
| 4 | `/send <đường_dẫn>` | Trong phiên chat | Gửi file cho peer đang chat |
| 5 | `/status <online\|away>` | Mọi nơi | Đổi trạng thái của bản thân |
| 6 | `/help` | Mọi nơi | Hiện hướng dẫn lệnh |
| 7 | `/quit` | Mọi nơi | Thoát chương trình (gửi BYE, dọn dẹp luồng) |
| — | *(văn bản thường)* | Trong phiên chat | Gửi tin nhắn trực tiếp cho peer đang chat |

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
├── lanchat.py          # Điểm khởi động: argparse, prompt_toolkit, 7 lệnh /lệnh + nhập văn bản thường để gửi tin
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
