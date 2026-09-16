@echo off
echo ==========================================
echo Starting RL-ADPath Dashboard...
echo ==========================================

echo [1] Installing Python backend dependencies...
pip install -r api\requirements.txt

echo [2] Starting FastAPI Backend on port 8000...
start cmd /k "cd api && uvicorn main:app --reload --host 127.0.0.1 --port 8000"

echo [3] Starting React Frontend on port 5173...
start cmd /k "cd dashboard && npm run dev"

echo Dashboard is starting. 
echo - Backend API: http://localhost:8000
echo - Frontend UI: http://localhost:5173
echo ==========================================
pause
