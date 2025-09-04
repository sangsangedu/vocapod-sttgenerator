@echo off
setlocal enabledelayedexpansion
if not exist venv (
  py -3 -m venv venv
)
call venv\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

REM 환경변수 로드(.env가 있으면)
if exist .env (
  for /f "usebackq tokens=1,2 delims==" %%i in (".env") do set %%i=%%j
)

REM ffmpeg 동봉 시 우선 사용
if exist ffmpeg\bin\ffmpeg.exe set FFMPEG_BIN=%cd%\ffmpeg\bin\ffmpeg.exe

set PYTHONPATH=%cd%\server
python server\app.py

pause