@echo off
chcp 65001 >nul
echo ========================================================
echo   NAP TOAN BO CSDL VA DU LIEU TEST MAU (SOA 7 SERVICES)
echo ========================================================
echo.

set "BASE_DIR=%~dp0"
set "PY_EXE=%BASE_DIR%backend\ticket_service\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=%BASE_DIR%backend\identity_service\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"

echo Dang ket noi MySQL (localhost:3306) va nap schema.sql...
"%PY_EXE%" -c "import sys, os, pymysql; from pymysql.constants import CLIENT; sql = open(sys.argv[1], encoding='utf-8').read(); conn = pymysql.connect(host='localhost', port=3306, user='root', password=os.getenv('MYSQL_PWD', '12345678'), charset='utf8mb4', autocommit=True, client_flag=CLIENT.MULTI_STATEMENTS); cur = conn.cursor(); cur.execute(sql); [None for _ in iter(cur.nextset, None)]; cur.close(); conn.close(); print('OK')" "%BASE_DIR%schema.sql"

if %ERRORLEVEL% NEQ 0 goto :FAILED

echo.
echo ========================================================
echo   [THANH CONG] DA NAP TOAN BO CSDL VA SEED DATA MAU!
echo   1. identity_db     - Admin, Organizer, Staff, 3 Customers
echo   2. event_db        - 5 su kien, Zone ghe ngoi/dung, Bang gia
echo   3. booking_db      - Don hang: Da mua, Giu cho 10p, Huy, Het han
echo   4. payment_db      - Giao dich VNPay Sandbox, Hoan tien, Idempotency
echo   5. ticket_db       - Ve QR ky so HMAC-SHA256, Chuyen nhuong, Check-in
echo   6. notification_db - 6 mau Email HTML + Lich su thong bao da gui
echo   7. reporting_db    - Thong ke doanh thu, Toc do ban ve, Doi soat 5%%
echo ========================================================
goto :END

:FAILED
echo.
echo [LOI] Khong the ket noi MySQL hoac nap schema.sql that bai.
echo Kiem tra MySQL Server dang chay o localhost:3306 (user: root, pass: 12345678),
echo hoac mo MySQL Workbench - File - Open SQL Script - chon schema.sql - bam Execute.

:END
pause
