"""
MedSentinel Pipeline — главный конвейер.

Связывает все компоненты:
Коннектор → Контекст → Анализатор → Нотификатор → Диспетчер

Если обнаружено критическое состояние:
1. Фельдшер/врач получает алерт (нотификатор)
2. Дежурный специалист по профилю получает данные пациента (диспетчер)
3. Это позволяет решить КУДА ЕХАТЬ ещё в пути
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from medsentinel.config import Config
from medsentinel.connectors.csv_demo import CSVDemoConnector
from medsentinel.core.analyzer import Analyzer
from medsentinel.core.alert import Alert
from medsentinel.core.dispatcher import Dispatcher, RoutingDecision
from medsentinel.llm.ollama import OllamaLLM
from medsentinel.notifiers.log import LogNotifier

if TYPE_CHECKING:
    from medsentinel.connectors.base import BaseConnector
    from medsentinel.llm.base import BaseLLM
    from medsentinel.notifiers.base import BaseNotifier

logger = logging.getLogger("medsentinel.pipeline")


class Pipeline:
    """Главный конвейер MedSentinel."""

    def __init__(
        self,
        connector: BaseConnector,
        llm: BaseLLM,
        notifier: BaseNotifier,
        config: Config,
        dispatcher: Dispatcher | None = None,
    ):
        self.connector = connector
        self.analyzer = Analyzer(llm=llm, config=config)
        self.notifier = notifier
        self.dispatcher = dispatcher
        self.config = config

    async def check_patient(self, patient_id: str) -> tuple[Alert | None, RoutingDecision | None]:
        """
        Проверить одного пациента.

        Returns:
            (Alert, RoutingDecision) если критично
            (None, None) если всё ок
        """
        logger.info("Проверка пациента: %s", patient_id)

        # 1. Получить контекст из МИС
        context = await self.connector.get_patient_context(patient_id)

        # 2. Анализ
        alert = await self.analyzer.analyze(context)

        if not alert:
            return None, None

        # 3. Отправить уведомление фельдшеру/врачу
        sent = await self.notifier.send(alert)
        if not sent:
            logger.error("Не удалось доставить алерт для %s", patient_id)

        # 4. Отправить данные дежурному специалисту (если диспетчер настроен)
        routing = None
        if self.dispatcher:
            patient_summary = context.to_prompt()
            routing = await self.dispatcher.dispatch(
                alert=alert,
                patient_context_summary=patient_summary,
            )
            if routing.specialists_notified:
                alert.dispatch_sent = True
                alert.routing_facility = routing.target_facility
                if not alert.routing_specialty:
                    alert.routing_specialty = routing.target_specialty
                logger.info(
                    "📤 Маршрутизация: %s → %s (%s)",
                    routing.target_specialty,
                    routing.target_facility,
                    ", ".join(routing.specialists_notified),
                )

        return alert, routing

    async def check_patients(self, patient_ids: list[str]) -> list[tuple[Alert, RoutingDecision | None]]:
        """Проверить список пациентов."""
        results = []
        for pid in patient_ids:
            try:
                alert, routing = await self.check_patient(pid)
                if alert:
                    results.append((alert, routing))
            except Exception as e:
                logger.error("Ошибка при проверке %s: %s", pid, e)
        return results

    @classmethod
    def from_config(cls, config: Config) -> Pipeline:
        """Создать Pipeline из конфигурации."""

        # Коннектор
        if config.connector.type == "csv_demo":
            connector = CSVDemoConnector(config.connector.path)
        elif config.connector.type == "fhir":
            from medsentinel.connectors.fhir import FHIRConnector
            connector = FHIRConnector(config.connector)
        else:
            raise ValueError(f"Неизвестный тип коннектора: {config.connector.type}")

        # LLM
        if config.llm.provider == "ollama":
            llm = OllamaLLM(config.llm)
        elif config.llm.provider == "api_proxy":
            from medsentinel.llm.api_proxy import APIProxyLLM
            llm = APIProxyLLM(config.llm)
        else:
            raise ValueError(f"Неизвестный LLM-провайдер: {config.llm.provider}")

        # Нотификатор
        if config.notifier.type == "log":
            notifier = LogNotifier(config.notifier.log_path)
        elif config.notifier.type == "webhook":
            from medsentinel.notifiers.webhook import WebhookNotifier
            notifier = WebhookNotifier(
                url=config.notifier.webhook_url,
            )
        elif config.notifier.type == "email":
            from medsentinel.notifiers.email import EmailNotifier
            notifier = EmailNotifier(
                smtp_host=config.notifier.smtp_host,
                smtp_port=config.notifier.smtp_port,
                recipients=config.notifier.recipients,
            )
        else:
            raise ValueError(f"Неизвестный тип нотификатора: {config.notifier.type}")

        # Диспетчер (если настроен)
        dispatcher = Dispatcher()

        return cls(
            connector=connector,
            llm=llm,
            notifier=notifier,
            config=config,
            dispatcher=dispatcher,
        )
