"""
Коннектор к Ollama (локальная LLM).

Ollama запускается на машине больницы.
Данные пациентов НЕ покидают контур.
"""

from __future__ import annotations

import httpx

from medsentinel.config import LLMConfig
from medsentinel.llm.base import BaseLLM


class OllamaLLM(BaseLLM):
    """Подключение к локальной Ollama."""

    def __init__(self, config: LLMConfig):
        self.model = config.model
        self.endpoint = config.endpoint.rstrip("/")
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self.endpoint}/api/chat"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        return data.get("message", {}).get("content", "")

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.endpoint}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False
