@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist ".venv\Scripts\python.exe" (
  echo Once README.md dosyasindaki kurulum adimlarini uygulayin.
  pause
  exit /b 1
)
echo http://127.0.0.1:8010 adresini acin. Demo giris: demo / demo
echo Durdurmak icin Ctrl+C basin.
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8010
pause
