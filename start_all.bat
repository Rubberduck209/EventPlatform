@echo off
chcp 65001 >nul
echo ========================================================
echo   KHOI CHAY HE THONG SOA EVENT PLATFORM MICROSERVICES
echo ========================================================
echo.

set "BASE_DIR=%~dp0"
set "SHARED_PYTHON=%BASE_DIR%backend\ticket_service\.venv\Scripts\python.exe"

echo [1/9] Khoi dong Identity Service (Port 8001)...
start "SOA - 1. Identity Service (Port 8001)" cmd /k "title SOA - 1. Identity Service (Port 8001) && cd /d "%BASE_DIR%backend\identity_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8001 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8001 --reload))"

echo [2/9] Khoi dong Event Service (Port 8002)...
start "SOA - 2. Event Service (Port 8002)" cmd /k "title SOA - 2. Event Service (Port 8002) && cd /d "%BASE_DIR%backend\event_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8002 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8002 --reload))"

echo [3/9] Khoi dong Booking Service (Port 8003)...
start "SOA - 3. Booking Service (Port 8003)" cmd /k "title SOA - 3. Booking Service (Port 8003) && cd /d "%BASE_DIR%backend\booking_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8003 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8003 --reload))"

echo [4/9] Khoi dong Payment Service (Port 8004)...
start "SOA - 4. Payment Service (Port 8004)" cmd /k "title SOA - 4. Payment Service (Port 8004) && cd /d "%BASE_DIR%backend\payment_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8004 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8004 --reload))"

echo [5/9] Khoi dong Ticket Service (Port 8005)...
start "SOA - 5. Ticket Service (Port 8005)" cmd /k "title SOA - 5. Ticket Service (Port 8005) && cd /d "%BASE_DIR%backend\ticket_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8005 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8005 --reload))"

echo [6/9] Khoi dong Notification Service (Port 8006)...
start "SOA - 6. Notification Service (Port 8006)" cmd /k "title SOA - 6. Notification Service (Port 8006) && cd /d "%BASE_DIR%backend\notification_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8006 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8006 --reload))"

echo [7/9] Khoi dong Reporting Service (Port 8007)...
start "SOA - 7. Reporting Service (Port 8007)" cmd /k "title SOA - 7. Reporting Service (Port 8007) && cd /d "%BASE_DIR%backend\reporting_service" && (if exist .venv\Scripts\python.exe (.venv\Scripts\python.exe -m uvicorn main:app --port 8007 --reload) else ("%SHARED_PYTHON%" -m uvicorn main:app --port 8007 --reload))"

echo [8/9] Khoi dong Frontend React (Port 3000)...
start "SOA - 8. Frontend React (Port 3000)" cmd /k "title SOA - 8. Frontend React (Port 3000) && cd /d "%BASE_DIR%frontend" && npm run dev"

echo [9/9] Khoi dong Ngrok Tunnel (Port 8005 Ticket QR)...
start "SOA - 9. Ngrok Tunnel (Port 8005)" cmd /k "title SOA - 9. Ngrok Tunnel (Port 8005) && cd /d "%BASE_DIR%" && ngrok start --all --config "%LOCALAPPDATA%\ngrok\ngrok.yml" --config "%BASE_DIR%ngrok.yml""

echo.
echo ========================================================
echo   DA BAT XONG 9 CUA SO DICH VU!
echo   - Frontend:        http://localhost:3000
echo   - Identity:        http://localhost:8001/docs
echo   - Event:           http://localhost:8002/docs
echo   - Booking:         http://localhost:8003/docs
echo   - Payment:         http://localhost:8004/docs
echo   - Ticket:          http://localhost:8005/docs
echo   - Notification:    http://localhost:8006/docs
echo   - Reporting:       http://localhost:8007/docs
echo   - Ngrok Inspector: http://127.0.0.1:4040
echo   - Ticket QR URL:   https://skipper-uplifting-jawline.ngrok-free.dev
echo ========================================================
pause
