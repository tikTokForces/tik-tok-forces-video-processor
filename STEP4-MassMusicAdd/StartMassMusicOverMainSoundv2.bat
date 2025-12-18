@echo off
REM Получаем путь до текущей папки, где находится BAT файл
cd /d "%~dp0"

REM Переход в директорию с Python скриптом (если нужно)
cd /d "%~dp0code"

REM Запуск Python скрипта
python "%~dp0code\massMusicOverMainSoundv2.py"
