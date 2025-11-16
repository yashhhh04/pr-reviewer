#!/bin/bash
# Start PR Review Agent Backend

echo "🚀 Starting PR Review Agent..."

# Activate virtual environment
source venv/Scripts/activate

# Start server
echo "📡 Server starting on http://127.0.0.1:8000"
echo "📊 UI Dashboard: http://127.0.0.1:8000"
echo "📖 API Docs: http://127.0.0.1:8000/docs"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

# Run uvicorn
python -m uvicorn server:app --host 127.0.0.1 --port 8000 --reload
