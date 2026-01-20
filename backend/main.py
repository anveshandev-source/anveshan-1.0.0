from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os

app = FastAPI(title="Exam RAG Engine")

# Allow Frontend to talk to Backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"status": "online", "message": "Industrial Exam Engine Ready"}

from sqlalchemy import text
from database import engine
from cache import get_redis_client

@app.get("/health")
async def health_check():
    status = {"database": "unknown", "redis": "unknown"}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        status["database"] = "connected"
    except Exception as e:
        status["database"] = f"disconnected: {str(e)}"

    try:
        redis_client = get_redis_client()
        await redis_client.ping()
        status["redis"] = "connected"
    except Exception as e:
        status["redis"] = f"disconnected: {str(e)}"
    
    return status