@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"
echo.
echo  ================================
echo    定时自动运行（每小时）
echo  ================================
echo.
:loop
python hot_topics_pipeline.py
echo.
echo  等待 60 分钟后再次运行...
timeout /t 3600 /nobreak >nul
goto loop
