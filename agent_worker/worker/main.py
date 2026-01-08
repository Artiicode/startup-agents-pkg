from __future__ import annotations

import json
import os
import time
from typing import Dict, Any, List

import httpx
from redis import Redis

AGENT_ID = os.environ["AGENT_ID"]
PROJECT_ID = os.environ["PROJECT_ID"]
AGENT_ROLE = os.environ.get("AGENT_ROLE", "worker")
AGENT_NAME = os.environ.get("AGENT_NAME", "Worker")
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
WORKER_MODEL = os.environ.get("WORKER_MODEL", "llama3.1:8b")
BACKEND_URL = os.environ.get("BACKEND_URL", "http://backend:8000").rstrip("/")

def stream_key_for_agent(agent_id: str) -> str:
    return f"agent:{agent_id}:tasks"

def stream_key_for_project(project_id: str) -> str:
    return f"project:{project_id}:events"

SYSTEM_PROMPTS = {
    "frontend": "You are a senior frontend engineer. Provide clean React code and clear structure. Keep it concise.",
    "backend": "You are a senior backend engineer. Provide maintainable FastAPI code and clear APIs. Keep it concise.",
    "designer": "You are a pragmatic UI/UX designer. Provide concise specs and UI guidance.",
    "game_engineer": "You are a game engineer. Provide architecture and core loop suggestions.",
    "game_designer": "You are a game designer. Provide mechanics, UX, and fun factor ideas.",
}

def ollama_chat(messages: List[Dict[str, str]]) -> str:
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {"model": WORKER_MODEL, "messages": messages, "stream": False, "options": {"temperature": 0.2}}
    with httpx.Client(timeout=180) as client:
        r = client.post(url, json=payload)
        r.raise_for_status()
        return r.json()["message"]["content"]

def send_agent_request(to_role: str | None, to_agent_id: str | None, content: str) -> None:
    payload = {
        "sender_agent_id": AGENT_ID,
        "content": content,
        "target_role": to_role,
        "target_agent_id": to_agent_id,
    }
    url = f"{BACKEND_URL}/projects/{PROJECT_ID}/agent_messages"
    with httpx.Client(timeout=30) as client:
        client.post(url, json=payload)

def main():
    r = Redis.from_url(REDIS_URL, decode_responses=True)
    agent_stream = stream_key_for_agent(AGENT_ID)
    project_stream = stream_key_for_project(PROJECT_ID)

    last_id = "0-0"
    sys = SYSTEM_PROMPTS.get(AGENT_ROLE, f"You are a helpful software agent in role: {AGENT_ROLE}. Keep responses concise.")
    project_context = ""

    # announce online
    r.xadd(project_stream, {"data": json.dumps({"type":"agent_status","agent_id":AGENT_ID,"name":AGENT_NAME,"role":AGENT_ROLE,"status":"online"}, ensure_ascii=False)})

    while True:
        res = r.xread({agent_stream: last_id}, block=15000, count=10)
        if not res:
            continue
        for _sname, entries in res:
            for entry_id, fields in entries:
                last_id = entry_id
                data = json.loads(fields["data"])
                msg_type = data.get("type")
                if msg_type == "context":
                    project_context = data.get("context", "")
                    continue
                if msg_type not in {"task", "message"}:
                    continue

                title = data.get("title","")
                desc = data.get("description","")
                inbound = data.get("content", "")
                from_agent = data.get("from_agent", "")
                context = data.get("context") or project_context

                prompt = [
                    {"role":"system","content": sys},
                    {"role":"user","content": (
                        "Project context:\n"
                        f"{context}\n\n"
                        f"Incoming from: {from_agent or 'system'}\n"
                        f"Task: {title}\n\n{desc}\n\n"
                        f"Message: {inbound}\n\n"
                        "Return JSON only with shape: "
                        '{"response": str, "requests": [{"to_role": str, "content": str}]} '
                        "Only include requests if you need another agent."
                    )}
                ]
                try:
                    answer = ollama_chat(prompt)
                except Exception as e:
                    answer = json.dumps({"response": f"[{AGENT_NAME}] Error calling LLM: {e}"}, ensure_ascii=False)

                response_text = answer
                requests: list[Dict[str, Any]] = []
                try:
                    payload = json.loads(answer)
                    response_text = payload.get("response", "")
                    requests = payload.get("requests", []) or []
                except json.JSONDecodeError:
                    response_text = answer

                r.xadd(project_stream, {"data": json.dumps({"type":"message","sender":AGENT_NAME,"content":response_text}, ensure_ascii=False)})

                for req in requests:
                    try:
                        send_agent_request(req.get("to_role"), req.get("to_agent_id"), req.get("content", ""))
                    except Exception:
                        pass

if __name__ == "__main__":
    main()
