"""
Логгер-нотификатор.

Записывает алерты в файл и выводит в консоль.
Используется для демо и тестирования.
В продакшене — дополняется email/webhook/SMS.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from medsentinel.core.alert import Alert
from medsentinel.notifiers.base import BaseNotifier

logger = logging.getLogger("medsentinel.notifier")


class LogNotifier(BaseNotifier):
    """Запись алертов в лог-файл и stdout."""

    def __init__(self, log_path: str = "./alerts.log"):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    async def send(self, alert: Alert) -> bool:
        # В консоль — человекочитаемый формат
        formatted = alert.format_for_doctor()
        print("\n" + "=" * 60)
        print(formatted)
        print("=" * 60 + "\n")

        # В файл — JSON для последующего анализа
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(alert.to_dict(), ensure_ascii=False) + "\n")
            logger.info("Алерт записан в %s", self.log_path)
            return True
        except Exception as e:
            logger.error("Ошибка записи алерта: %s", e)
            return False
