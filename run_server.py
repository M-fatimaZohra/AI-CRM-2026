"""
Start uvicorn using default ProactorEventLoop on Windows.
WinError 10054 crashes are silenced via the custom exception handler in main.py.
"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "production.api.main:app",
        host="127.0.0.1",
        port=8000,
    )
