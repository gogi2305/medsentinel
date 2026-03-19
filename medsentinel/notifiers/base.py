"""Базовый интерфейс для отправки уведомлений."""

from __future__ import annotations

from abc import ABC, abstractmethod

from medsentinel.core.alert import Alert


class BaseNotifier(ABC):
    """Базовый класс для всех каналов уведомлений."""

    @abstractmethod
    async def send(self, alert: Alert) -> bool:
        """
        Отправить уведомление.

        Returns:
            True если уведомление доставлено, False если нет.
        """
        ...
