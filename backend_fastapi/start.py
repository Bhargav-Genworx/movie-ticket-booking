#!/usr/bin/env python3
"""
FastAPI Movie Ticket Booking Backend Startup Script
"""
import uvicorn
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

if __name__ == "__main__":
    # Get port from environment or default to 3000 (same as Node.js backend)
    port = int(os.getenv("PORT", 3000))
    
    print(f"🚀 Starting FastAPI Movie Ticket Booking Backend on port {port}")
    print("📚 API Documentation will be available at:")
    print(f"   - Swagger UI: http://localhost:{port}/docs")
    print(f"   - ReDoc: http://localhost:{port}/redoc")
    
    # Start the server
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
