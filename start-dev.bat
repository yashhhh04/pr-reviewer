@echo off
REM Start PR Review Agent Backend

echo.
echo ========================================
echo    PR Review Agent - Starting Server
echo ========================================
echo.

REM Activate virtual environment
call venv\Scripts\activate.bat

echo [INFO] Server starting on http://127.0.0.1:8000
echo [INFO] UI Dashboard: http://127.0.0.1:8000
echo [INFO] API Docs: http://127.0.0.1:8000/docs
echo.
echo Press Ctrl+C to stop the server
echo.

REM Run uvicorn
python -m uvicorn server:app --host 127.0.0.1 --port 8000 --reload
