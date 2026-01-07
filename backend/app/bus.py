from __future__ import annotations

import json
from typing import Any, Dict, Optional
from redis import Redis
from app.settings import settings

def redis_client() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)

def stream_key_for_agent(agent_id: str) -> str:
    return f"agent:{agent_id}:tasks"

def stream_key_for_project(project_id: str) -> str:
    return f"project:{project_id}:events"

def xadd(stream: str, data: Dict[str, Any]) -> str:
    r = redis_client()
    return r.xadd(stream, {"data": json.dumps(data, ensure_ascii=False)})

def xread(stream: str, last_id: str, block_ms: int = 15000):
    r = redis_client()
    return r.xread({stream: last_id}, block=block_ms, count=50)
