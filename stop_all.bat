@echo off
chcp 65001 >nul
echo ========================================================
echo   DANG DUNG TOAN BO DICH VU SOA EVENT PLATFORM
echo   (Ports: 8001, 8002, 8003, 8004, 8005, 8006, 8007, 3000)
echo ========================================================
echo.

for %%p in (8001 8002 8003 8004 8005 8006 8007 3000) do (
    for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%%p " ^| findstr "LISTENING"') do (
        echo - Dang tat tien trinh tren Port %%p (PID: %%a)...
        taskkill /F /T /PID %%a >nul 2>&1
    )
)

for %%t in (
    "1. Identity Service - Port 8001"
    "2. Event Service - Port 8002"
    "3. Booking Service - Port 8003"
    "4. Payment Service - Port 8004"
    "5. Ticket Service - Port 8005"
    "6. Notification Service - Port 8006"
    "7. Reporting Service - Port 8007"
    "8. Frontend React - Port 3000"
) do (
    taskkill /F /T /FI "WINDOWTITLE eq %%~t*" >nul 2>&1
)

echo.
echo ========================================================
echo   [HOAN TAT] DA DUNG TAT CA 8 DICH VU VA DONG CUA SO!
echo ========================================================
pause
