@echo off
chcp 65001 >nul
echo ========================================================
echo   DANG DUNG TOAN BO DICH VU SOA EVENT PLATFORM
echo   (Ports: 8001-8007, 3000, Ngrok 4040)
echo ========================================================
echo.

echo - Dang tat Ngrok...
taskkill /F /T /IM ngrok.exe >nul 2>&1

for %%p in (8001 8002 8003 8004 8005 8006 8007 3000 4040) do (
    for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%%p " ^| findstr "LISTENING"') do (
        echo - Dang tat tien trinh tren Port %%p (PID: %%a)...
        taskkill /F /T /PID %%a >nul 2>&1
    )
)

echo - Dang dong tat ca cua so CMD cua cac service...
powershell -NoProfile -Command "Get-Process cmd -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like '*SOA - *' -or $_.MainWindowTitle -like '*Port 800*' -or $_.MainWindowTitle -like '*Port 3000*' -or $_.MainWindowTitle -like '*Ngrok*' } | Stop-Process -Force" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq SOA - *" >nul 2>&1

echo.
echo ========================================================
echo   [HOAN TAT] DA DUNG TAT CA DICH VU VA DONG HET CUA SO!
echo ========================================================
pause
