"""
Email-нотификатор.

Отправляет алерт на почту врачу или заведующему.
Дополнительный канал — основной должен быть webhook в МИС.
"""

from __future__ import annotations

import logging
import smtplib
from email.mime.text import MIMEText

from medsentinel.core.alert import Alert
from medsentinel.notifiers.base import BaseNotifier

logger = logging.getLogger("medsentinel.notifier.email")


class EmailNotifier(BaseNotifier):
    """Отправка алертов по email."""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int = 587,
        username: str | None = None,
        password: str | None = None,
        sender: str = "medsentinel@hospital.local",
        recipients: list[str] | None = None,
    ):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.sender = sender
        self.recipients = recipients or []

    async def send(self, alert: Alert) -> bool:
        if not self.recipients:
            logger.warning("Нет получателей для email-уведомления")
            return False

        subject = f"[MedSentinel] [{alert.severity.value.upper()}] {alert.title}"
        body = alert.format_for_doctor()

        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = self.sender
        msg["To"] = ", ".join(self.recipients)

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as server:
                if self.username and self.password:
                    server.starttls()
                    server.login(self.username, self.password)
                server.sendmail(self.sender, self.recipients, msg.as_string())

            logger.info("Email отправлен: %s → %s", subject, self.recipients)
            return True

        except Exception as e:
            logger.error("Ошибка отправки email: %s", e)
            return False
