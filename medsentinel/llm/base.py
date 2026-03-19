"""Базовый интерфейс для LLM-провайдеров."""

from __future__ import annotations

from abc import ABC, abstractmethod


class BaseLLM(ABC):
    """Базовый класс для всех LLM-провайдеров."""

    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """
        Отправить запрос к LLM и получить ответ.

        Args:
            system_prompt: системный промпт (роль и правила)
            user_prompt: данные пациента

        Returns:
            Текстовый ответ модели (ожидается JSON)
        """
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Проверить доступность LLM."""
        ...
