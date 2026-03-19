"""
Диспетчер маршрутизации.

Когда система обнаруживает критическое состояние, диспетчер:
1. Определяет, какой специалист нужен (невролог, кардиолог, хирург и т.д.)
2. Автоматически отправляет данные пациента + алерт дежурному врачу
   по профилю в ближайшее подходящее учреждение
3. Это позволяет решить КУДА ЕХАТЬ ещё в пути

Сценарий:
  Фельдшер на скорой → система видит признаки инсульта →
  → алерт фельдшеру + ОДНОВРЕМЕННО отправка дежурному неврологу
  в сосудистый центр → невролог уже готовится → скорая едет туда,
  а не в ближайшую больницу без нейрохирурга.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from medsentinel.core.alert import Alert, Severity

logger = logging.getLogger("medsentinel.dispatcher")


@dataclass
class Specialist:
    """Дежурный специалист, которому можно отправить алерт."""

    name: str                    # ФИО или позывной
    specialty: str               # невролог, кардиолог, хирург, реаниматолог
    facility: str                # учреждение (БСМП, ОКБ, Сосудистый центр №3)
    contact: str                 # email / телефон / webhook endpoint
    contact_type: str = "webhook"  # webhook / email / sms
    is_on_duty: bool = True


@dataclass
class RoutingDecision:
    """Решение о маршрутизации пациента."""

    target_specialty: str                    # какой специалист нужен
    target_facility: str | None = None       # куда везти (если известно)
    specialists_notified: list[str] = field(default_factory=list)  # кого уведомили
    reason: str = ""                         # почему именно этот профиль
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_specialty": self.target_specialty,
            "target_facility": self.target_facility,
            "specialists_notified": self.specialists_notified,
            "reason": self.reason,
            "timestamp": self.timestamp,
        }


# Маппинг: ключевые слова в алерте → профиль специалиста
# Это базовые правила. LLM тоже указывает профиль в ответе,
# но правила работают как fallback.
ROUTING_RULES: dict[str, list[str]] = {
    "невролог": [
        "инсульт", "онмк", "гемипарез", "дизартрия", "афазия",
        "парез", "паралич", "нарушение речи", "асимметрия лица",
        "менингит", "судороги", "эпилепсия", "кома",
    ],
    "кардиолог": [
        "инфаркт", "окс", "стенокардия", "stemi", "тропонин",
        "аритмия", "фибрилляция", "остановка сердца", "st-подъём",
        "брадикардия", "тахикардия желудочковая",
    ],
    "хирург": [
        "кровотечение", "перитонит", "аппендицит", "травма живота",
        "ранение", "разрыв", "перфорация",
    ],
    "нейрохирург": [
        "кровоизлияние", "гематома субдуральная", "эпидуральная",
        "черепно-мозговая травма", "чмт",
    ],
    "реаниматолог": [
        "сепсис", "шок", "полиорганная", "остановка дыхания",
        "клиническая смерть", "анафилаксия", "отёк квинке",
    ],
    "пульмонолог": [
        "тэла", "тромбоэмболия", "пневмоторакс",
        "дыхательная недостаточность", "астматический статус",
    ],
    "токсиколог": [
        "отравление", "передозировка", "интоксикация",
    ],
}


class Dispatcher:
    """
    Диспетчер маршрутизации.

    Принимает алерт, определяет нужного специалиста,
    отправляет данные дежурному врачу.
    """

    def __init__(
        self,
        specialists: list[Specialist] | None = None,
        notifier_factory: Any = None,
    ):
        self.specialists = specialists or []
        self.notifier_factory = notifier_factory

    def determine_specialty(self, alert: Alert) -> str:
        """
        Определить, какой специалист нужен, по содержанию алерта.

        Сначала проверяет поле routing_specialty (если LLM указала).
        Затем — правила по ключевым словам.
        """
        # Если LLM уже указала специальность
        if hasattr(alert, "routing_specialty") and alert.routing_specialty:
            return alert.routing_specialty

        # Fallback: поиск по ключевым словам в тексте алерта
        text = (
            f"{alert.title} {alert.explanation} "
            f"{' '.join(alert.recommended_actions)}"
        ).lower()

        scores: dict[str, int] = {}
        for specialty, keywords in ROUTING_RULES.items():
            score = sum(1 for kw in keywords if kw in text)
            if score > 0:
                scores[specialty] = score

        if scores:
            return max(scores, key=scores.get)

        # Если ничего не подошло — реаниматолог (универсальный)
        return "реаниматолог"

    def find_on_duty(self, specialty: str) -> list[Specialist]:
        """Найти дежурных специалистов нужного профиля."""
        return [
            s for s in self.specialists
            if s.specialty == specialty and s.is_on_duty
        ]

    async def dispatch(
        self,
        alert: Alert,
        patient_context_summary: str = "",
    ) -> RoutingDecision:
        """
        Выполнить маршрутизацию:
        1. Определить специальность
        2. Найти дежурных
        3. Отправить им алерт + данные пациента
        4. Вернуть решение о маршрутизации
        """
        specialty = self.determine_specialty(alert)
        on_duty = self.find_on_duty(specialty)

        decision = RoutingDecision(
            target_specialty=specialty,
            reason=f"Алерт: {alert.title}",
        )

        if not on_duty:
            logger.warning(
                "Нет дежурных специалистов по профилю '%s'. "
                "Данные НЕ отправлены автоматически.",
                specialty,
            )
            decision.specialists_notified = []
            return decision

        # Формируем пакет для отправки
        dispatch_payload = _build_dispatch_payload(
            alert, specialty, patient_context_summary
        )

        notified = []
        for specialist in on_duty:
            success = await self._send_to_specialist(specialist, dispatch_payload)
            if success:
                notified.append(f"{specialist.name} ({specialist.facility})")
                logger.info(
                    "📤 Данные отправлены: %s → %s (%s)",
                    specialty,
                    specialist.name,
                    specialist.facility,
                )

        decision.specialists_notified = notified
        if on_duty:
            decision.target_facility = on_duty[0].facility

        return decision

    async def _send_to_specialist(
        self,
        specialist: Specialist,
        payload: dict,
    ) -> bool:
        """Отправить данные конкретному специалисту."""
        # Здесь подключается реальный канал доставки
        # В MVP — просто лог
        logger.info(
            "→ Отправка [%s] %s: %s",
            specialist.contact_type,
            specialist.name,
            specialist.contact,
        )

        if specialist.contact_type == "webhook" and self.notifier_factory:
            try:
                from medsentinel.notifiers.webhook import WebhookNotifier

                notifier = WebhookNotifier(url=specialist.contact)
                # Создаём временный Alert для отправки
                from medsentinel.core.alert import Alert as AlertClass
                return await notifier.send(
                    AlertClass(**{
                        k: v for k, v in payload.items()
                        if k in AlertClass.__dataclass_fields__
                    })
                )
            except Exception as e:
                logger.error("Ошибка отправки webhook: %s", e)
                return False

        # Fallback: логируем (для демо и тестов)
        print(f"\n{'─'*60}")
        print(f"📤 АВТОМАТИЧЕСКАЯ ОТПРАВКА ДЕЖУРНОМУ СПЕЦИАЛИСТУ")
        print(f"   Кому: {specialist.name} ({specialist.specialty})")
        print(f"   Учреждение: {specialist.facility}")
        print(f"   Канал: {specialist.contact_type} → {specialist.contact}")
        print(f"   Алерт: {payload.get('title', '—')}")
        print(f"   Рекомендация: везти в {specialist.facility}")
        print(f"{'─'*60}\n")

        return True


def _build_dispatch_payload(
    alert: Alert,
    specialty: str,
    patient_summary: str,
) -> dict:
    """Собрать пакет данных для отправки специалисту."""
    return {
        "type": "medsentinel_dispatch",
        "severity": alert.severity.value,
        "title": alert.title,
        "explanation": alert.explanation,
        "recommended_actions": alert.recommended_actions,
        "time_window": alert.time_window,
        "confidence": alert.confidence,
        "patient_id": alert.patient_id,
        "patient_summary": patient_summary,
        "requested_specialty": specialty,
        "timestamp": alert.timestamp,
        "message": (
            f"ВНИМАНИЕ: MedSentinel обнаружил критическое состояние.\n"
            f"Требуется: {specialty}\n"
            f"Состояние: {alert.title}\n"
            f"Причина: {alert.explanation}\n"
            f"Время: {alert.time_window or 'срочно'}\n"
            f"\nДанные пациента:\n{patient_summary}"
        ),
    }
