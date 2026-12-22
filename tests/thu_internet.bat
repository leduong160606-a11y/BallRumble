@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
title Ball Rumble - Thu choi qua Internet
netstat -an | find ":5090" | find "LISTENING" >nul && goto :ready
start "May chu Ball Rumble" "%~dp0..\2_mo_may_chu.bat"
call :findpy
echo Doi may chu va ten mien san sang...
timeout /t 20 /nobreak >nul
:ready
call :findpy
%PY% test_internet.py
echo.
pause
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
