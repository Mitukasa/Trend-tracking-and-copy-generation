@echo off
cd /d "%~dp0"
echo.
echo  ================================
echo    Start Web Interface
echo  ================================
echo.

REM Check if port 5000 is in use
netstat -ano | findstr ":5000" | findstr "LISTENING" >nul 2>&1
if %errorlevel% == 0 (
    echo  [INFO] Server already running on port 5000
    echo.
    echo  Opening browser...
    start http://localhost:5000
    echo.
    echo  To restart, close the previous window first
    echo.
    pause
    exit /b 0
)

echo  Starting server...
echo  Browser will open in 3 seconds
echo  URL: http://localhost:5000
echo.
echo  Press Ctrl+C to stop
echo.

REM Open browser after 3 seconds
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://localhost:5000"

REM Start server
python web_app.py

if errorlevel 1 (
    echo.
    echo  ========================================
    echo  [ERROR] Server failed to start!
    echo  ========================================
    echo.
    echo  Possible causes:
    echo  1. Port 5000 is occupied by another program
    echo  2. Python environment issue
    echo  3. Missing files
    echo.
    echo  Solutions:
    echo  - Close the program using port 5000
    echo  - Or change the port in web_app.py
    echo.
)

echo.
pause
