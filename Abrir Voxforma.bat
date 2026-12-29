@echo off
cd /d "%~dp0"
if exist "python\pythonw.exe" goto abrir
call "%~dp0Instalar - Install.bat"
exit /b
:abrir
start "" "%~dp0python\pythonw.exe" "%~dp0servidor.py"
