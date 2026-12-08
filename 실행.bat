@echo off
chcp 65001 > nul
rem 해외채권 월간실적 보고 앱 실행 (더블클릭)
cd /d "%~dp0"
title 해외채권 월간실적 보고

if not exist ".venv\Scripts\python.exe" (
    echo 가상환경^(.venv^)을 찾을 수 없습니다. 개발 담당자에게 설치를 요청해주세요.
    pause
    exit /b 1
)

rem 이미 실행 중이면 브라우저만 연다
netstat -ano | findstr /r /c:":8501 .*LISTENING" > nul
if %errorlevel%==0 (
    echo 앱이 이미 실행 중입니다. 브라우저를 엽니다.
    start "" http://localhost:8501
    timeout /t 3 > nul
    exit /b 0
)

echo 앱을 시작합니다. 잠시 후 브라우저가 열립니다.
echo 사용을 마치면 이 창을 닫아주세요. 창을 닫으면 앱이 종료됩니다.
start "" /b cmd /c "timeout /t 4 > nul & start "" http://localhost:8501"
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501
