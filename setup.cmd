@echo off
rem One-time setup for ET-Notes: makes .venv with Python 3.12, installs Qt for Python, builds the starter
rem T-Notes.exe (it keeps the name ET-Notes had until 1.6.0), puts ET-Notes on the desktop and in the Start menu,
rem and starts it. "setup.cmd /quiet" does the same without starting ET-Notes or waiting for a key at the end.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 (
    echo Python 3.12 is needed: https://www.python.org/downloads/
    if /i not "%~1"=="/quiet" pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Installing the packages failed - see the messages above.
  if /i not "%~1"=="/quiet" pause
  exit /b 1
)
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /win32icon:assets\t-notes.ico /reference:System.Windows.Forms.dll /out:T-Notes.exe launcher\TNotesLauncher.cs
if errorlevel 1 (
  echo Building T-Notes.exe failed - see the messages above.
  if /i not "%~1"=="/quiet" pause
  exit /b 1
)
set "TN_DIR=%~dp0"
rem The shortcuts are called ET-Notes; a T-Notes shortcut of an earlier setup that starts this copy goes.
powershell -NoProfile -Command "$dir = $env:TN_DIR; $shell = New-Object -ComObject WScript.Shell; foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { $old = Join-Path $folder 'T-Notes.lnk'; if ((Test-Path $old) -and ($shell.CreateShortcut($old).TargetPath -eq (Join-Path $dir 'T-Notes.exe'))) { Remove-Item $old }; $link = $shell.CreateShortcut((Join-Path $folder 'ET-Notes.lnk')); $link.TargetPath = (Join-Path $dir 'T-Notes.exe'); $link.WorkingDirectory = $dir; $link.Description = 'ET-Notes: day plan, notes, screenshots, clipboard and codes'; $link.Save() }"
echo.
echo Setup finished. ET-Notes is on the desktop and in the Start menu.
echo Press Ctrl+Alt+N in any program to open it.
if /i "%~1"=="/quiet" exit /b 0
start "" "%~dp0T-Notes.exe"
pause
