@echo off
chcp 65001 >nul
cd /d "%~dp0"
python gui_agent.py
echo.
echo (Окно приложения закрыто. Если выше есть текст ошибки - пришли его для разбора.)
pause
