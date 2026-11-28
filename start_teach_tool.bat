@echo off
rem Item teaching tool (record demos, train, 9-cell test): start the server and open the browser when it is ready.
rem Close this window (or Ctrl+C) to stop. Do not run together with start_robot_web.bat.
cd /d "%~dp0dev"
start "" powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 120;$i++){try{Invoke-WebRequest http://127.0.0.1:8020/api/info -UseBasicParsing -TimeoutSec 20 | Out-Null; Start-Process http://localhost:8020; break}catch{Start-Sleep 1}}"
".venv\Scripts\python.exe" -m uvicorn app.teach:app --port 8020
pause
