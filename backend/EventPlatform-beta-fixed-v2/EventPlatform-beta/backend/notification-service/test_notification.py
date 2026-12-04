import os
import threading
import time

import requests
from dotenv import load_dotenv

load_dotenv()
BASE = "http://localhost:8006"
KEY = os.getenv("INTERNAL_API_KEY", "")
HEADERS = {"x-internal-key": KEY}
RUN = int(time.time())

passed = 0
failed = 0


def check(name, actual, expected):
    global passed, failed
    ok = actual == expected
    passed += ok
    failed += (not ok)
    print(("PASS" if ok else "FAIL"), "-", name, "| thực tế:", actual, "| kỳ vọng:", expected)


def send(payload, headers=HEADERS):
    return requests.post(f"{BASE}/api/v1/notifications/send", json=payload, headers=headers)


def get(notification_id):
    return requests.get(f"{BASE}/api/v1/notifications/{notification_id}", headers=HEADERS).json()


def wait_done(notification_id, seconds=5):
    for _ in range(seconds * 10):
        data = get(notification_id)
        if data["status"] not in ("PENDING", "PROCESSING"):
            return data
        time.sleep(0.1)
    return get(notification_id)


def held_payload(**extra):
    payload = {
        "template_code": "BOOKING_HELD",
        "recipient_email": "khach@example.com",
        "recipient_user_id": "u1",
        "event_reference_id": "52",
        "variables": {
            "user_name": "Nguyễn Văn A",
            "event_title": "TDTU Music Festival",
            "booking_id": 52,
            "seats_text": "C01, C02",
            "total_amount": 450000,
            "expires_at": "10:15 12/11/2026",
        },
    }
    payload.update(extra)
    return payload


print("--- Test 1: gửi thông báo ở chế độ SANDBOX ---")
r = send(held_payload())
check("Nhận yêu cầu gửi", r.status_code, 202)
done = wait_done(r.json()["id"])
check("Thư được xử lý xong (SENT)", done["status"], "SENT")
check("Tiền được định dạng trong nội dung", "450.000 đ" in done["content"], True)

print("\n--- Test 2: chống chèn mã độc vào nội dung ---")
payload = held_payload()
payload["variables"]["user_name"] = "<script>alert(1)</script>"
done = wait_done(send(payload).json()["id"])
check("Ký tự HTML bị thoát", "&lt;script&gt;" in done["content"] and "<script>" not in done["content"], True)

print("\n--- Test 3: dữ liệu sai ---")
check("Thiếu biến của mẫu", send({
    "template_code": "PAYMENT_SUCCESS", "recipient_email": "khach@example.com",
    "variables": {"user_name": "An"},
}).status_code, 422)
check("Mẫu không tồn tại", send(held_payload(template_code="KHONG_CO")).status_code, 404)
check("Email sai định dạng", send(held_payload(recipient_email="khong-phai-email")).status_code, 422)
check("Không có khóa nội bộ", send(held_payload(), headers={}).status_code, 401)

print("\n--- Test 4: chống gửi trùng bằng dedupe_key ---")
key = f"TEST-SEQ-{RUN}"
first = send(held_payload(dedupe_key=key))
second = send(held_payload(dedupe_key=key))
check("Lần 2 bị nhận ra là trùng", second.status_code, 200)
check("Lần 2 trả về đúng thông báo của lần 1", second.json()["id"], first.json()["id"])

print("\n--- Test 5: 20 request cùng dedupe_key một lúc ---")
race_key = f"TEST-RACE-{RUN}"
codes = [None] * 20


def worker(i):
    codes[i] = send(held_payload(dedupe_key=race_key)).status_code


threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
[t.start() for t in threads]
[t.join() for t in threads]
check("Chỉ 1 request tạo được thông báo (202)", codes.count(202), 1)
check("19 request còn lại bị nhận là trùng (200)", codes.count(200), 19)

print("\n--- Test 6: xem thư và danh sách ---")
preview = requests.get(f"{BASE}/api/v1/notifications/{first.json()['id']}/preview")
check("Xem thư trong hộp thư ảo", (preview.status_code, "<html" in preview.text), (200, True))
listing = requests.get(f"{BASE}/api/v1/notifications", params={"email": "khach@example.com", "limit": 5}, headers=HEADERS)
check("Danh sách thông báo của một email", (listing.status_code, len(listing.json()) > 0), (200, True))

print(f"\nTổng: {passed} PASS, {failed} FAIL")