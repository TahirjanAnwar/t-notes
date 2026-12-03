@echo off
rem Builds dist\T-Notes.exe, the one-file T-Notes for downloads (it runs without Python). Needs setup.cmd first.
rem Then check it:  .venv\Scripts\python.exe tools\check_app.py --exe dist\T-Notes.exe
setlocal
cd /d "%~dp0.."
rem Only Windows' own folders on PATH, so no other program's DLLs end up in the exe.
set "PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.cmd first.
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --quiet pyinstaller==6.22.3 || exit /b 1
".venv\Scripts\python.exe" -m PyInstaller tnotes.spec --noconfirm --clean || exit /b 1
echo.
echo Built dist\T-Notes.exe
