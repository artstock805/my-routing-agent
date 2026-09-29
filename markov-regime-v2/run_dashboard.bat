@echo off
chcp 65001 >nul
cd /d "%~dp0"

powershell -NoProfile -Command "exit [int]((Get-NetTCPConnection -LocalPort 8501 -State Listen -ErrorAction SilentlyContinue) -ne $null)"
if %errorlevel%==1 (
    start "" "http://127.0.0.1:8501"
    exit /b
)

set "LOG=%~dp0streamlit.log"
rem SEC-001 (docs/audit_v1.md): bind loopback only -- v1 omitted
rem --server.address and was confirmed reachable from LAN/WAN.
start "" /min cmd /c ""%~dp0.venv\Scripts\python.exe" -m streamlit run app.py --server.headless true --server.port 8501 --server.address 127.0.0.1 > "%LOG%" 2>&1"

timeout /t 6 /nobreak >nul
start "" "http://127.0.0.1:8501"
exit /b
