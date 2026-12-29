@echo off
setlocal
cd /d "%~dp0"
title Voxforma
if not exist "motores\instalar.py" (
  echo.
  echo  Primero descomprime el .zip entero: clic derecho, "Extraer todo".
  echo  First extract the whole .zip: right click, "Extract all".
  echo.
  pause
  exit /b 1
)
set "P=%LOCALAPPDATA%\Voxforma instalador"
set "A=%P%\python.tar.gz"
set "U=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16+20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
set "H=51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da"
if exist "%P%\listo.txt" goto abrir
echo.
echo  Preparando el instalador, son unos 20 MB...
echo  Getting the installer ready, about 20 MB...
echo.
if exist "%P%\python" rmdir /s /q "%P%\python"
if not exist "%P%" mkdir "%P%"
"%SystemRoot%\System32\curl.exe" -L --fail --retry 5 --retry-delay 2 --progress-bar -o "%A%" "%U%"
if errorlevel 1 goto fallo
"%SystemRoot%\System32\certutil.exe" -hashfile "%A%" SHA256 > "%P%\huella.txt"
if errorlevel 1 goto fallo
"%SystemRoot%\System32\findstr.exe" /i "%H%" "%P%\huella.txt" >nul
if errorlevel 1 goto fallo
"%SystemRoot%\System32\tar.exe" -xf "%A%" -C "%P%"
if errorlevel 1 goto fallo
if not exist "%P%\python\pythonw.exe" goto fallo
del "%A%" "%P%\huella.txt"
echo listo> "%P%\listo.txt"
:abrir
start "" "%P%\python\pythonw.exe" "%~dp0motores\instalar.py"
exit /b 0
:fallo
echo.
echo  No se pudo descargar. Revisa la conexion a internet y vuelve a abrir este archivo.
echo  The download failed. Check your internet connection and open this file again.
echo.
pause
exit /b 1
