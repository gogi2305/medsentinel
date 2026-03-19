"""
Прокси к облачным LLM с барьером обезличивания.

Если нет возможности запустить Ollama локально,
можно использовать облачные API (Claude, DeepSeek, OpenAI).
Но данные пациента ОБЕЗЛИЧИВАЮТСЯ перед отправкой.
"""

from __future__ import annotations

import re

import httpx

from medsentinel.config import LLMConfig
from medsentinel.llm.base import BaseLLM


class APIProxyLLM(BaseLLM):
    """
    Прокси к облачным LLM.

    Поддерживает OpenAI-совместимый API (OpenAI, DeepSeek, и т.д.).
    """

    def __init__(self, config: LLMConfig):
        self.model = config.model
        self.endpoint = config.endpoint.rstrip("/")
        self.api_key = config.api_key
        self.temperature = config.temperature
        self.max_tokens = config.max_tokens
        self.anonymize = config.anonymize

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        if self.anonymize:
            user_prompt = _anonymize(user_prompt)

        url = f"{self.endpoint}/chat/completions"
        headers = {
            "Content-Type": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        return data["choices"][0]["message"]["content"]

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{self.endpoint}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                return resp.status_code == 200
        except Exception:
            return False


def _anonymize(text: str) -> str:
    """
    Обезличивание данных перед отправкой в облако.

    Убирает ФИО, даты рождения, адреса, телефоны, СНИЛС, паспортные данные.
    Медицинские данные (диагнозы, симптомы, препараты) СОХРАНЯЮТСЯ —
    они нужны для анализа.
    """
    # ФИО (кириллица): Иванов Иван Иванович → [ФИО]
    text = re.sub(
        r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+",
        "[ФИО]",
        text,
    )

    # Телефоны
    text = re.sub(
        r"[\+]?[78][\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}",
        "[ТЕЛЕФОН]",
        text,
    )

    # Даты рождения (ДД.ММ.ГГГГ)
    text = re.sub(
        r"\b\d{2}\.\d{2}\.\d{4}\b",
        "[ДАТА]",
        text,
    )

    # СНИЛС (ХХХ-ХХХ-ХХХ ХХ)
    text = re.sub(
        r"\b\d{3}-\d{3}-\d{3}\s?\d{2}\b",
        "[СНИЛС]",
        text,
    )

    # Паспорт (серия и номер)
    text = re.sub(
        r"\b\d{2}\s?\d{2}\s?\d{6}\b",
        "[ПАСПОРТ]",
        text,
    )

    # Email
    text = re.sub(
        r"\b[\w\.\-]+@[\w\.\-]+\.\w+\b",
        "[EMAIL]",
        text,
    )

    # Адреса — сложно, но хотя бы убираем «ул.», «д.», «кв.»
    text = re.sub(
        r"(ул\.|улица|пр\.|проспект|д\.|дом|кв\.|квартира)\s*[\w\d\.\,\s]+",
        "[АДРЕС]",
        text,
    )

    return text
