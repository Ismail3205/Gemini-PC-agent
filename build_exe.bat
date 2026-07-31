@echo off
cd /d "%~dp0"

echo === Установка зависимостей ===
pip install -r requirements.txt
pip install pyinstaller
if errorlevel 1 (
    echo Не удалось поставить зависимости - смотри вывод выше.
    pause
    exit /b 1
)

echo.
echo === Определяю путь к customtkinter (нужны её файлы темы .json/.otf) ===
set CTK_PATH=
for /f "delims=" %%i in ('python -c "import customtkinter, os; print(os.path.dirname(customtkinter.__file__))"') do set CTK_PATH=%%i

if "%CTK_PATH%"=="" (
    echo Не удалось найти customtkinter через python -c. Проверь, что pip install прошёл успешно.
    pause
    exit /b 1
)
echo Найдено: %CTK_PATH%

echo.
echo === Сборка GeminiPCAgent (может занять пару минут) ===
REM --onedir обязателен: у customtkinter есть свои .json/.otf файлы темы, которые
REM --onefile не умеет паковать (см. официальный packaging-гайд customtkinter).
REM --windowed прячет консольное окно - открывается только окно приложения.
pyinstaller --noconfirm --onedir --windowed --name "GeminiPCAgent" ^
    --add-data "%CTK_PATH%;customtkinter/" ^
    gui_agent.py

echo.
if exist "dist\GeminiPCAgent\GeminiPCAgent.exe" (
    echo === Готово ===
    echo Приложение лежит в: dist\GeminiPCAgent\GeminiPCAgent.exe
    echo.
    echo Это ПАПКА, не один файл - так требует customtkinter из-за файлов темы.
    echo Переноси dist\GeminiPCAgent\ целиком ^(например на рабочий стол^), можно
    echo сделать ярлык на .exe внутри неё. Python на целевом ПК уже не нужен.
    echo config.json, presets\ и agent_log.txt появятся рядом с .exe при первом запуске.
) else (
    echo === Сборка не удалась - смотри вывод PyInstaller выше ===
)
pause
