@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0infrastructure\start-docker.ps1"
if errorlevel 1 (
  echo.
  echo Le demarrage a rencontre un probleme. Consulter le message ci-dessus.
  pause
)
endlocal
