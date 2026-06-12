@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"
echo.
echo  ================================
echo    热点抓取 + 文案生成
echo  ================================
echo.
python hot_topics_pipeline.py %*
echo.
pause
