@echo off
REM Video Downloader engine - Windows
REM Usage: double-click, or run  run-windows.bat
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    set "PY=python"
  ) else (
    echo.
    echo   [!] Python 3 is not installed.
    echo       Install it from https://www.python.org/downloads/  ^(tick "Add python.exe to PATH"^)
    echo       or run:  winget install Python.Python.3.12
    echo.
    pause
    exit /b 1
  )
)

if not exist ".venv" (
  echo   ... creating virtual environment ^(one time^)
  %PY% -m venv .venv
)

call ".venv\Scripts\activate.bat"

echo   ... installing / updating yt-dlp
python -m pip install --quiet --upgrade pip
python -m pip install --quiet --upgrade -r requirements.txt

where ffmpeg >nul 2>nul
if not %errorlevel%==0 (
  echo.
  echo   Note: ffmpeg is not on PATH. Downloads still work, but merging
  echo         video+audio ^(needed for higher YouTube qualities^) will not.
  echo         Install it:  winget install Gyan.FFmpeg
  echo.
)

python engine\app.py %*
pause
