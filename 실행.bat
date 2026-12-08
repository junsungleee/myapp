@echo off
chcp 65001 > nul
rem 해외채권 월간실적 보고 앱 실행 (더블클릭)
rem 같은 사내 네트워크의 다른 PC에서도 http://이PC주소:8501 로 접속할 수 있게 연다.
cd /d "%~dp0"
title 해외채권 월간실적 보고

if not exist ".venv\Scripts\python.exe" (
    echo 가상환경^(.venv^)을 찾을 수 없습니다. 개발 담당자에게 설치를 요청해주세요.
    pause
    exit /b 1
)

rem 이 PC의 사내망 주소 (주소는 바뀔 수 있어 실행할 때마다 확인)
set "LANIP="
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127|169\.254)\.' } | Select-Object -First 1).IPAddress"`) do set "LANIP=%%i"

rem 이미 실행 중이면 주소만 안내하고 브라우저를 연다
netstat -ano | findstr /r /c:":8501 .*LISTENING" > nul
if %errorlevel%==0 (
    echo 앱이 이미 실행 중입니다. 브라우저를 엽니다.
    if defined LANIP echo 다른 PC 접속 주소: http://%LANIP%:8501
    start "" http://127.0.0.1:8501
    timeout /t 5 > nul
    exit /b 0
)

echo 앱을 시작합니다. 잠시 후 브라우저가 열립니다.
echo.
echo   이 PC에서:      http://localhost:8501
if defined LANIP echo   다른 PC에서:    http://%LANIP%:8501   ^(같은 사내 네트워크만^)
echo.
echo 사용을 마치면 이 창을 닫아주세요. 창을 닫으면 다른 PC에서도 접속이 끊깁니다.
echo.
start "" /b cmd /c "timeout /t 4 > nul & start "" http://127.0.0.1:8501"
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501 --server.address 0.0.0.0
