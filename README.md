# EventHub — Nền tảng Quản lý Sự kiện & Bán vé Trực tuyến (SOA Microservices)

Đồ án cuối kỳ môn **Kiến trúc Hướng Dịch vụ (SOA — 504070)** — Khoa Công nghệ Thông tin, Trường Đại học Tôn Đức Thắng.

Hệ thống được xây dựng theo kiến trúc **Microservices** gồm **7 dịch vụ độc lập**, **7 cơ sở dữ liệu MySQL riêng biệt (Database-per-Service)**, giao diện **React + Vite**, đóng gói triển khai bằng **Docker & Docker Compose**, public Internet qua **Ngrok**, và giám sát thời gian thực bằng **Prometheus & Grafana**.

---

## 1. Kiến trúc hệ thống & Cổng dịch vụ

| Thành phần | Công nghệ | Cổng (Port) | Truy cập |
| :--- | :--- | :---: | :--- |
| **Frontend Web App** | React 18 + Vite + Nginx | `3000` | `http://localhost:3000` |
| **1. Identity Service** | FastAPI + MySQL (`identity_db`) | `8001` | `http://localhost:8001/docs` |
| **2. Event Service** | FastAPI + MySQL (`event_db`) | `8002` | `http://localhost:8002/docs` |
| **3. Booking Service** | FastAPI + MySQL (`booking_db`) | `8003` | `http://localhost:8003/docs` |
| **4. Payment Service** | FastAPI + MySQL (`payment_db`) + VNPay | `8004` | `http://localhost:8004/docs` |
| **5. Ticket Service** | FastAPI + MySQL (`ticket_db`) + QR HMAC | `8005` | `http://localhost:8005/docs` |
| **6. Notification Service** | FastAPI + MySQL (`notification_db`) + SMTP | `8006` | `http://localhost:8006/docs` |
| **7. Reporting Service** | FastAPI + MySQL (`reporting_db`) | `8007` | `http://localhost:8007/docs` |
| **MySQL 8.0 (Docker)** | 7 logical databases từ `schema.sql` | `3307` | `127.0.0.1:3307` (`root` / `12345678`) |
| **Prometheus** | Thu thập `/metrics` của 7 service | `9090` | `http://localhost:9090/targets` |
| **Grafana Dashboard** | Giám sát RPS, Latency, 5xx, CPU, RAM | `3001` | `http://localhost:3001` (`admin` / `admin`) |

---

## 2. Hướng dẫn khởi chạy hệ thống

### Yêu cầu môi trường
- **Docker Desktop** (đang chạy ở chế độ Linux containers).
- *(Tùy chọn)* **Ngrok** để mở truy cập từ Internet, **MySQL Workbench** để xem 7 database.

### Cách 1: Chạy trọn bộ bằng Docker Compose (Khuyên dùng)
Mở PowerShell / CMD tại thư mục gốc dự án và chạy:

```powershell
docker compose up -d --build
```

- Lần đầu khởi chạy sẽ mất khoảng 2–4 phút để build image và tự động nạp dữ liệu mẫu từ `schema.sql` vào `eventhub-mysql`.
- Kiểm tra trạng thái các container:
  ```powershell
  docker compose ps
  ```
- Mở **MySQL Workbench** tạo kết nối tới `127.0.0.1`, port **`3307`**, user **`root`**, password **`12345678`** để xem đủ 7 database.

### Cách 2: Chạy Docker nhưng dùng MySQL Local (cổng 3306 trên Windows)
Nếu muốn giữ nguyên dữ liệu trên MySQL local hiện có:
```powershell
docker compose -f docker-compose.yml -f docker-compose.local-db.yml up -d --build --scale mysql=0
```

### Cách 3: Public truy cập từ Internet qua Ngrok
Mở một cửa sổ terminal khác tại thư mục dự án:
- **PowerShell:**
  ```powershell
  ngrok start --all --config "$env:LOCALAPPDATA\ngrok\ngrok.yml" --config "ngrok.yml"
  ```
- **CMD:**
  ```cmd
  ngrok start --all --config "%LOCALAPPDATA%\ngrok\ngrok.yml" --config "ngrok.yml"
  ```

### Dừng hệ thống & Reset dữ liệu mẫu
- **Reset nhanh toàn bộ 7 DB trong Docker về dữ liệu mẫu gốc (3 giây, không cần tắt Docker):**
  ```powershell
  docker exec eventhub-mysql sh -c "mysql -uroot -p12345678 --default-character-set=utf8mb4 < /docker-entrypoint-initdb.d/01-schema.sql"
  ```
- **Dừng toàn bộ container (giữ nguyên dữ liệu):**
  ```powershell
  docker compose down
  ```
- **Dừng và xóa sạch volume để khởi tạo lại MySQL từ đầu:**
  ```powershell
  docker compose down -v
  docker compose up -d
  ```

---

## 3. Danh sách Tài khoản Mẫu & Mật khẩu

> **Mật khẩu mặc định chung cho toàn bộ tài khoản mẫu:** **`123456`**

### A. Cổng Người dùng (Tab *Người dùng* → *Đăng nhập*)

| Vai trò | Email / Tên đăng nhập | Mật khẩu | Họ tên hiển thị | Ghi chú |
| :--- | :--- | :---: | :--- | :--- |
| **Quản trị viên (Admin)** | `admin` | `123456` | Quản Trị Viên Hệ Thống | Duyệt BTC, xem doanh thu toàn sàn & duyệt đối soát |
| **Quản trị viên (Admin)** | `admin@platform.com` | `123456` | Platform Administrator | Tài khoản Admin dự phòng |
| **Ban tổ chức (Organizer)** | `organizer@gmail.com` | `123456` | Công ty Sự Kiện TDTU | Mã tổ chức: **`ORG-006`** (đã được duyệt) |
| **Khách hàng (Customer)** | `customer1@gmail.com` | `123456` | Nguyễn Văn An | Có sẵn vé & lịch sử đơn mẫu |
| **Khách hàng (Customer)** | `customer2@gmail.com` | `123456` | Trần Thị Bích | Có sẵn vé mẫu |
| **Khách hàng (Customer)** | `customer3@tdtu.edu.vn` | `123456` | Lê Hoàng Nam | Tài khoản khách hàng mẫu |
| **Khách hàng (Chờ duyệt BTC)** | `pending_org@gmail.com` | `123456` | Công ty Tổ chức Giải trí Trẻ | Có sẵn hồ sơ KYC ở trạng thái `PENDING` để Admin test duyệt |

*(Ngoài ra có thể bấm **Sign in with Google** hoặc **Đăng ký miễn phí** bằng Gmail thật để test nhận email xác nhận, vé điện tử QR và tệp lịch `.ics`.)*

### B. Cổng Nhân viên (Tab *Nhân viên* / Nút *Cổng Nhân viên*)

| Vai trò | Mã Ban tổ chức | Tên đăng nhập | Mật khẩu | Họ tên | Sự kiện được phân công sẵn |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **Nhân viên (Staff)** | `ORG-006` *(hoặc `6`)* | `staff` | `123456` | Phạm Minh Quân | Sự kiện #1 (`CHECKIN`, `VIEW_ATTENDEES`) |
| **Nhân viên (Staff)** | `ORG-006` *(hoặc `6`)* | `staff1` | `123456` | Nguyễn Văn Soát Vé 1 | Sự kiện #1, #2 (`CHECKIN`, `VIEW_ATTENDEES`) |

### C. Tài khoản Giám sát & Thanh toán Test
- **Grafana (`http://localhost:3001`):** `admin` / `admin`
- **VNPay Sandbox (Ngân hàng `NCB`):**
  - Số thẻ: `9704198526191432198`
  - Tên chủ thẻ: `NGUYEN VAN A`
  - Ngày phát hành: `07/15`
  - Mã OTP: `123456`

---

## 4. Tài liệu thiết kế đính kèm
- **Đặc tả Use Cases:** [USECASE_SPECIFICATIONS.md](USECASE_SPECIFICATIONS.md) & [USECASE_DIAGRAM.md](USECASE_DIAGRAM.md)
- **Sơ đồ ERD:** [ERD_DIAGRAM.drawio](ERD_DIAGRAM.drawio), [ERD_DIAGRAM.md](ERD_DIAGRAM.md) và 7 file tách theo từng DB trong thư mục `erd/`
- **Mô tả 7 Microservices & API:** [mô_tả_các_service.md](mô_tả_các_service.md) & [API_design.docx](API_design.docx)
- **Thư mục tài liệu in ấn & Slide:** `tài liệu/`
