@echo off
rem One-time setup for T-Notes: makes .venv with Python 3.12, installs Qt for Python, builds T-Notes.exe,
rem puts T-Notes on the desktop and in the Start menu, and starts it.
rem "setup.cmd /quiet" does the same without starting T-Notes or waiting for a key at the end.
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
powershell -NoProfile -Command "$dir = $env:TN_DIR; $shell = New-Object -ComObject WScript.Shell; foreach ($folder in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { $link = $shell.CreateShortcut((Join-Path $folder 'T-Notes.lnk')); $link.TargetPath = (Join-Path $dir 'T-Notes.exe'); $link.WorkingDirectory = $dir; $link.Description = 'T-Notes: day plan, notes, codes and clipboard'; $link.Save() }"
echo.
echo Setup finished. T-Notes is on the desktop and in the Start menu.
echo Press Ctrl+Alt+N in any program to open it.
if /i "%~1"=="/quiet" exit /b 0
start "" "%~dp0T-Notes.exe"
pause
