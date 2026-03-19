"""
Модуль алертов.

Определяет структуру уведомления и парсит ответ LLM.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class Severity(str, Enum):
    CRITICAL = "critical"   # жизнеугрожающее, минуты на счету
    HIGH = "high"           # серьёзное, требует внимания в ближайший час
    MEDIUM = "medium"       # стоит обратить внимание
    NONE = "none"           # всё в порядке


@dataclass
class Alert:
    """Уведомление для врача."""

    severity: Severity
    title: str                          # краткий заголовок
    explanation: str                    # почему система считает это критичным
    recommended_actions: list[str]      # что рекомендуется сделать
    time_window: str | None = None      # сколько времени есть (если применимо)
    confidence: float = 0.0             # уверенность модели (0-1)
    patient_id: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    acknowledged: bool = False          # подтвердил ли врач прочтение
    doctor_response: str | None = None  # реакция врача

    # Маршрутизация (заполняется LLM или диспетчером)
    routing_specialty: str | None = None    # какой специалист нужен
    routing_facility: str | None = None     # куда везти (если известно)
    dispatch_sent: bool = False             # отправлено ли дежурному

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity.value,
            "title": self.title,
            "explanation": self.explanation,
            "recommended_actions": self.recommended_actions,
            "time_window": self.time_window,
            "confidence": self.confidence,
            "patient_id": self.patient_id,
            "timestamp": self.timestamp,
            "acknowledged": self.acknowledged,
            "doctor_response": self.doctor_response,
            "routing_specialty": self.routing_specialty,
            "routing_facility": self.routing_facility,
            "dispatch_sent": self.dispatch_sent,
        }

    def format_for_doctor(self) -> str:
        """Форматирование алерта для отображения врачу."""
        lines = []
        if self.severity == Severity.CRITICAL:
            lines.append("⚠️  КРИТИЧЕСКОЕ СОСТОЯНИЕ")
        elif self.severity == Severity.HIGH:
            lines.append("🔴 ТРЕБУЕТ ВНИМАНИЯ")
        else:
            lines.append("🟡 ОБРАТИТЕ ВНИМАНИЕ")

        lines.append(f"\n{self.title}")
        lines.append(f"\nПочему: {self.explanation}")

        if self.time_window:
            lines.append(f"\nВремя: {self.time_window}")

        if self.recommended_actions:
            lines.append("\nРекомендуемые действия:")
            for i, action in enumerate(self.recommended_actions, 1):
                lines.append(f"  {i}. {action}")

        lines.append(f"\nУверенность системы: {self.confidence:.0%}")
        lines.append(f"Время: {self.timestamp}")

        if self.routing_specialty:
            lines.append(f"\n🏥 Требуется специалист: {self.routing_specialty}")
        if self.routing_facility:
            lines.append(f"   Рекомендуемое учреждение: {self.routing_facility}")
        if self.dispatch_sent:
            lines.append(f"   ✅ Данные отправлены дежурному специалисту")

        lines.append(
            "\n--- Пожалуйста, подтвердите прочтение ---"
        )

        return "\n".join(lines)


def parse_llm_response(raw_response: str, patient_id: str = "") -> Alert | None:
    """
    Парсит ответ LLM и возвращает Alert или None (если не критично).

    LLM должна отвечать в JSON-формате (см. системный промпт в analyzer.py).
    """
    # Попытка извлечь JSON из ответа
    json_match = re.search(r"\{[\s\S]*\}", raw_response)
    if not json_match:
        return None

    try:
        data = json.loads(json_match.group())
    except json.JSONDecodeError:
        return None

    severity_str = data.get("severity", "none").lower()
    if severity_str == "none" or severity_str not in {s.value for s in Severity}:
        return None

    severity = Severity(severity_str)

    return Alert(
        severity=severity,
        title=data.get("title", "Требуется внимание"),
        explanation=data.get("explanation", ""),
        recommended_actions=data.get("recommended_actions", []),
        time_window=data.get("time_window"),
        confidence=float(data.get("confidence", 0.5)),
        patient_id=patient_id,
        routing_specialty=data.get("routing_specialty"),
    )
