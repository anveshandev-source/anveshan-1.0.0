import os
import redis.asyncio as redis

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# Create a global pool or client factory
redis_pool = redis.ConnectionPool.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)

def get_redis_client():
    return redis.Redis(connection_pool=redis_pool)
