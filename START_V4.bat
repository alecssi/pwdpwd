@echo off
cd /d "%~dp0"
set PORT=5054
python -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Open http://127.0.0.1:5054 in your browser.
python app.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. Review the error above.
pause
exit /b 1
