@echo off
chcp 65001 >nul
echo ========================================================
echo   NAP TOAN BO CSDL VA DU LIEU TEST MAU (SOA 7 SERVICES)
echo ========================================================
echo.

set MYSQL_PWD=12345678
mysql --default-character-set=utf8mb4 -u root -p12345678 < "%~dp0schema.sql"

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ========================================================
    echo   [THANH CONG] DA NAP TOAN BO CSDL VA SEED DATA MAU!
    echo   1. identity_db     (Admin, Organizer, Staff, 3 Customers)
    echo   2. event_db        (5 su kien, Zone ghe ngoi/dung, Bang gia)
    echo   3. booking_db      (Don hang: Da mua, Giu cho 10p, Huy, Het han)
    echo   4. payment_db      (Giao dich VNPay Sandbox, Hoan tien, Idempotency)
    echo   5. ticket_db       (Ve QR ky so HMAC-SHA256, Chuyen nhuong, Check-in)
    echo   6. notification_db (6 mau Email HTML + Lich su thong bao da gui)
    echo   7. reporting_db    (Thong ke doanh thu, Toc do ban ve, Doi soat 5%%)
    echo ========================================================
) else (
    echo.
    echo [LOI] Khong the nap tu dong qua lenh mysql.
    echo Vui long mo MySQL Workbench / Navicat va chay file schema.sql.
)
pause
