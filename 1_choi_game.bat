@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Ball Rumble
call :findpy
if defined PY goto :libs
echo Chua co Python. Dang tu cai, can mang Internet, mat vai phut...
winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
call :findpy
if defined PY goto :libs
echo Khong tu cai duoc Python. Hay cai tu https://www.python.org/downloads/
echo Khi cai nho TICH o "Add python.exe to PATH", roi mo lai file nay.
pause
exit /b 1
:libs
%PY% -c "import pygame" >nul 2>nul
if not errorlevel 1 goto :play
echo Lan dau mo game: dang cai thu vien pygame-ce, khoang 11 MB...
%PY% -m pip install --disable-pip-version-check -r requirements.txt
%PY% -c "import pygame" >nul 2>nul
if errorlevel 1 (
  echo Cai dat that bai. Kiem tra mang Internet roi mo lai file nay.
  pause
  exit /b 1
)
:play
set PW=%PY:python.exe=pythonw.exe%
start "Ball Rumble" %PW% main.py
exit /b

:findpy
set "PY="
for %%V in (314 313 312 311 310 39) do (
  if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
    set PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
    exit /b
  )
)
py -3 --version >nul 2>nul && (set "PY=py -3" & exit /b)
python --version >nul 2>nul && (set "PY=python" & exit /b)
exit /b
