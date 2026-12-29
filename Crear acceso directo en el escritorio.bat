@echo off
set "VOXFORMA=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$b=$env:VOXFORMA; $s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Voxforma.lnk'); $s.TargetPath=$b+'python\pythonw.exe'; $s.Arguments=[char]34+$b+'servidor.py'+[char]34; $s.WorkingDirectory=$b; $s.IconLocation=$b+'voxforma.ico'; $s.Save(); if((Get-UICulture).TwoLetterISOLanguageName -eq 'es'){'Listo: ya tienes Voxforma en el escritorio.'}else{'Done: Voxforma is now on your desktop.'}"
pause
