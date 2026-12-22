@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
title May chu Ball Rumble - GIU CUA SO NAY MO
set "HOST=ball.mingdcode.cloud"
set "TUNNEL=ball-pc"
set "DATA=%~dp0..\BallRumble_DuLieu"
if not exist "%DATA%" mkdir "%DATA%"
set "LOG=%DATA%\tunnel.log"
echo ==== %date% %time% ==== > "%LOG%"
call :findpy
if not defined PY (
  echo Chua co Python. Hay mo 1_choi_game.bat truoc.
  pause & exit /b 1
)

echo [1/3] Mo cong tuong lua cho may cung Wi-Fi...
netsh advfirewall firewall show rule name="Ball Rumble UDP" >nul 2>nul
if errorlevel 1 (
  echo       Windows se hoi quyen quan tri, bam YES. Bam NO thi chi choi duoc tren may nay va qua Internet.
  powershell -NoProfile -Command "Start-Process cmd -Verb RunAs -WindowStyle Hidden -ArgumentList '/c netsh advfirewall firewall add rule name=\"Ball Rumble TCP\" dir=in action=allow protocol=TCP localport=5090 & netsh advfirewall firewall add rule name=\"Ball Rumble UDP\" dir=in action=allow protocol=UDP localport=5090-5091'" >nul 2>nul
)

echo [2/3] Mo may chu...
start "" /b %PY% -u main.py server
timeout /t 3 /nobreak >nul

echo [3/3] Mo duong Internet %HOST%...
call :findcf
if not defined CF (
  echo       May nay chua co cloudflared nen chi choi cung Wi-Fi.
  echo       Muon choi Internet: winget install Cloudflare.cloudflared, roi mo lai file nay.
  pause >nul & exit /b
)
if not exist "%USERPROFILE%\.cloudflared\cert.pem" (
  echo       Trinh duyet se mo: dang nhap Cloudflare, chon mingdcode.cloud, bam Authorize.
  %CF% tunnel login
)
%CF% tunnel info %TUNNEL% >> "%LOG%" 2>&1 || %CF% tunnel create %TUNNEL% >> "%LOG%" 2>&1
%CF% tunnel route dns %TUNNEL% %HOST% >> "%LOG%" 2>&1
echo.
echo SAN SANG. Ban be mo game, chon "Internet" (hoac "Cung Wi-Fi") roi dang nhap.
echo.
%CF% tunnel --logfile "%DATA%\tunnel_run.log" --loglevel warn run --url http://127.0.0.1:5090 %TUNNEL%
pause
exit /b

:findcf
set "CF="
where cloudflared >nul 2>nul && (set "CF=cloudflared" & exit /b)
if exist "%ProgramFiles%\cloudflared\cloudflared.exe" (set CF="%ProgramFiles%\cloudflared\cloudflared.exe" & exit /b)
if exist "%ProgramFiles(x86)%\cloudflared\cloudflared.exe" (set CF="%ProgramFiles(x86)%\cloudflared\cloudflared.exe" & exit /b)
for /d %%D in ("%LOCALAPPDATA%\Microsoft\WinGet\Packages\Cloudflare.cloudflared*") do if exist "%%D\cloudflared.exe" (set CF="%%D\cloudflared.exe" & exit /b)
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
