@echo off
rem Robot web dashboard: start the server (real robot) and open the browser when it is ready.
rem Close this window (or Ctrl+C) to stop the server. Do not run together with start_teach_tool.bat.
cd /d "%~dp0dev"
set ROBOT=real
start "" powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 120;$i++){try{Invoke-WebRequest http://127.0.0.1:8000/api/status -UseBasicParsing -TimeoutSec 10 | Out-Null; Start-Process http://localhost:8000; break}catch{Start-Sleep 1}}"
".venv\Scripts\python.exe" -m uvicorn app.server:app --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 1
pause
