@echo off
setlocal
set "ENVROOT=%USERPROFILE%\.cache\hushcut\venv"
where ffmpeg.exe >nul 2>&1 || goto :noffmpeg
where ffprobe.exe >nul 2>&1 || goto :noffmpeg
if not exist "%ENVROOT%\Scripts\pythonw.exe" goto :setup
if exist "%ENVROOT%\Lib\site-packages\faster_whisper\__init__.py" goto :run
:setup
echo Setting up Hushcut for this Windows account...
python -m venv "%ENVROOT%" || goto :failed
"%ENVROOT%\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt" || goto :failed
where nvidia-smi.exe >nul 2>&1
if errorlevel 1 goto :run
echo Installing NVIDIA libraries...
"%ENVROOT%\Scripts\python.exe" -m pip install -r "%~dp0requirements-gpu.txt"
if errorlevel 1 echo GPU installation failed. CPU processing is available.
:run
start "" "%ENVROOT%\Scripts\pythonw.exe" -B "%~dp0start.pyw" %*
exit /b 0
:noffmpeg
echo Install FFmpeg and ffprobe on PATH before opening Hushcut.
pause
exit /b 1
:failed
echo Setup failed. Check Python 3.13, your internet connection and available disk space.
pause
exit /b 1