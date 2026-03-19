"""
Webhook-нотификатор.

Отправляет алерт по HTTP в МИС или любую систему,
которая принимает POST-запросы с JSON.

Это основной способ интеграции в продакшене:
МИС получает алерт и показывает его врачу в своём интерфейсе.
"""

from __future__ import annotations

import logging

import httpx

from medsentinel.core.alert import Alert
from medsentinel.notifiers.base import BaseNotifier

logger = logging.getLogger("medsentinel.notifier.webhook")


class WebhookNotifier(BaseNotifier):
    """Отправка алертов по HTTP webhook."""

    def __init__(self, url: str, auth_token: str | None = None, timeout: float = 10.0):
        self.url = url
        self.auth_token = auth_token
        self.timeout = timeout

    async def send(self, alert: Alert) -> bool:
        headers = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    self.url,
                    json=alert.to_dict(),
                    headers=headers,
                )

                if resp.status_code in (200, 201, 202):
                    logger.info("Алерт отправлен: %s → %s", alert.title, self.url)
                    return True
                else:
                    logger.error(
                        "Ошибка отправки: HTTP %s — %s",
                        resp.status_code,
                        resp.text[:200],
                    )
                    return False

        except Exception as e:
            logger.error("Не удалось отправить алерт: %s", e)
            return False
