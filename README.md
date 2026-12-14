# Báo cáo đồ án Socket LAN chat and File Sharing - Mạng Máy Tính

## 1. Thông tin sinh viên

- **Môn học:** Mạng Máy Tính - Học Kỳ: 2026 - 2027
- **Họ và tên - MSSV:**
  - Mã Hữu Phúc - 25120419
  - Nguyễn Trần Thành Phát - 25120409
  - Trịnh Tuấn Phát - 25120411
- **Giáo viên hướng dẫn:**
  - Nguyễn Thanh Quân

---

# LAN Chat P2P

Ứng dụng chat ngang hàng (P2P) qua mạng LAN sử dụng UDP Discovery và TCP Chat.

## Yêu cầu

- Python 3.10+
- Thư viện bên ngoài: `prompt_toolkit`

## Cài đặt

```bash
# Tạo môi trường ảo (khuyến khích)
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

# Cài đặt thư viện
pip install -r requirements.txt
```

## Cách chạy

### Nhiều máy trong LAN

```bash
python lanchat.py --name <Tên_của_bạn>
# Ví dụ:
python lanchat.py --name Phuc
python lanchat.py --name Phat --port 5002
```

### Test trên 1 máy (không có mạng LAN)

Mở nhiều terminal, dùng địa chỉ broadcast loopback `127.255.255.255`:

```bash
# Terminal 1
python lanchat.py --name Phuc --port 5001 --bcast 127.255.255.255

# Terminal 2
python lanchat.py --name Phat --port 5002 --bcast 127.255.255.255
```

### Tham số dòng lệnh

| Tham số   | Mặc định                        | Mô tả                 |
| --------- | ------------------------------- | --------------------- |
| `--name`  | _(bắt buộc)_                    | Tên hiển thị của bạn  |
| `--port`  | `5001`                          | Cổng TCP lắng nghe    |
| `--bcast` | `None` _(tự tính từ Wi-Fi/LAN)_ | Địa chỉ UDP broadcast |

## Các lệnh

Có **7 lệnh bắt đầu bằng `/`** và **1 thao tác nhập văn bản thường** để gửi tin nhắn:

| #   | Lệnh / Thao tác          | Ngữ cảnh         | Mô tả                                                             |
| --- | ------------------------ | ---------------- | ----------------------------------------------------------------- |
| 1   | `/list`                  | Mọi nơi          | Xem danh sách peer đang online (kèm trạng thái & số tin chưa đọc) |
| 2   | `/chat <tên\|số>`        | Sảnh chính       | Mở phiên chat với peer (theo tên hoặc số thứ tự trong `/list`)    |
| 3   | `/leave`                 | Trong phiên chat | Rời phiên chat, trở về sảnh chính                                 |
| 4   | `/send <đường_dẫn>`      | Trong phiên chat | Gửi file cho peer đang chat                                       |
| 5   | `/status <online\|away>` | Mọi nơi          | Đổi trạng thái của bản thân                                       |
| 6   | `/help`                  | Mọi nơi          | Hiện hướng dẫn lệnh                                               |
| 7   | `/quit`                  | Mọi nơi          | Thoát chương trình (gửi BYE, dọn dẹp luồng)                       |
| —   | _(văn bản thường)_       | Trong phiên chat | Gửi tin nhắn trực tiếp cho peer đang chat                         |

## Kiểm thử

### 1. Kiểm tra cú pháp

```bash
python -m py_compile common.py discovery.py tcp_chat.py file_transfer.py lanchat.py
```

### 2. Kiểm thử trên 1 máy (2 terminal)

1. Mở 2 terminal và chạy với `--name`, `--port` khác nhau kèm `--bcast 127.255.255.255`.
2. **Discovery & Trạng thái:** Đợi ~3 giây, gõ `/list` ở cả 2 bên để xác nhận thấy nhau; thử `/status away` và `/quit` để kiểm tra cập nhật trạng thái/offline.
3. **Chat & Unread:** Dùng `/chat <tên|số>` nhắn qua lại hai chiều; thử mở chat với người khác hoặc về `/leave` rồi gửi tin từ peer còn lại để kiểm tra bộ đếm tin chưa đọc (`Chưa đọc`) và khả năng giữ nguyên dòng đang gõ khi có tin mới đến.
4. **Truyền tệp nền & xử lý lỗi:**
   - Tạo tệp lớn (50–100 MB) — ví dụ trên Windows: `fsutil file createnew test_50mb.bin 52428800` — rồi dùng `/send test_50mb.bin` trong khi vẫn nhắn tin bình thường.
   - Gửi lại tệp cùng tên nhiều lần để kiểm tra tự động đổi tên `test_50mb (1).bin`, `test_50mb (2).bin` trong `downloads/`.
   - Thử `/send duong_dan_khong_ton_tai` để xác nhận báo lỗi gọn và không crash.
   - Bấm `Ctrl+C` ở bên gửi khi đang truyền dở để kiểm tra tệp tải dở trong `downloads/` được xóa sạch.

### 3. Kiểm thử trên mạng LAN / Wi-Fi thật (2–3 máy)

- Kết nối các máy vào cùng mạng Wi-Fi/LAN, chạy `python lanchat.py --name <Tên> --port 5001` (không cần `--bcast 127.255.255.255`).
- Nếu không thấy peer trong `/list`, kiểm tra **Windows Firewall** (hoặc `ufw` trên Linux) đã mở cổng **UDP 9999** và **TCP 5001** chưa.

## Cấu trúc dự án

```
p2p-chat/
├── .gitignore          # Bỏ qua __pycache__, .vscode, file tải về
├── requirements.txt    # Thư viện: prompt_toolkit
├── README.md           # Hướng dẫn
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

| Loại     | Định dạng payload                     |
| -------- | ------------------------------------- |
| Báo danh | `HELLO\|<name>\|<tcp_port>\|<status>` |
| Thoát    | `BYE\|<name>`                         |

### TCP Framing

Mỗi gói tin gồm **4-byte length header** (big-endian uint32) + **payload UTF-8**:

| Loại         | Định dạng payload                        |
| ------------ | ---------------------------------------- |
| Tin nhắn     | `MSG\|<sender>\|<text>`                  |
| Header file  | `FILE\|<sender>\|<filename>\|<filesize>` |
| Đóng kết nối | `BYE\|<sender>`                          |

## Phân chia công việc

| Người                  | File phụ trách                                                  |
| ---------------------- | --------------------------------------------------------------- |
| Trịnh Tuấn Phát        | `discovery.py`, `lanchat.py`                                    |
| Nguyễn Trần Thành Phát | `tcp_chat.py`                                                   |
| Mã Hữu Phúc            | `file_transfer.py`, `common.py`, `README.md`, GitHub, Wireshark |
