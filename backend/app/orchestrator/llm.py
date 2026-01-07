from __future__ import annotations

from typing import List, Dict, Optional
import httpx

from app.settings import settings

class OllamaClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")

    async def chat(self, model: str, messages: List[Dict[str, str]], temperature: float = 0.2) -> str:
        # Ollama chat endpoint
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": model,
            "messages": messages,
            "options": {"temperature": temperature},
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
            return data["message"]["content"]

    async def embed(self, model: str, text: str) -> list[float]:
        url = f"{self.base_url}/api/embeddings"
        payload = {"model": model, "prompt": text}
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
            return data["embedding"]
