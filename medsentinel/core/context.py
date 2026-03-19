"""
Сборщик контекста пациента.

Подтягивает из МИС/базы полный профиль:
- хронические диагнозы
- текущие назначения
- история госпитализаций
- аллергии
- последние анализы
- данные текущего визита
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Medication:
    name: str
    dosage: str
    frequency: str
    start_date: str | None = None


@dataclass
class Diagnosis:
    code: str  # МКБ-10
    name: str
    date: str
    is_chronic: bool = False


@dataclass
class LabResult:
    test_name: str
    value: str
    unit: str
    reference_range: str
    date: str
    is_critical: bool = False


@dataclass
class Visit:
    date: str
    complaints: str
    diagnosis: str | None = None
    outcome: str | None = None


@dataclass
class PatientContext:
    """Полный контекст пациента для анализа."""

    # Идентификация (обезличенная)
    patient_id: str
    age: int
    sex: str

    # Из базы (история)
    chronic_diagnoses: list[Diagnosis] = field(default_factory=list)
    current_medications: list[Medication] = field(default_factory=list)
    allergies: list[str] = field(default_factory=list)
    recent_visits: list[Visit] = field(default_factory=list)
    recent_labs: list[LabResult] = field(default_factory=list)

    # Текущий визит
    current_complaints: str = ""
    current_vitals: dict[str, Any] = field(default_factory=dict)
    current_examination: str = ""
    current_imaging: str = ""  # описание снимков
    current_doctor_assessment: str = ""  # что думает врач

    # Контекст работы (где система используется)
    setting: str = ""  # "скорая" / "приёмный покой" / "стационар" / ""

    # Мета
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_prompt(self) -> str:
        """Преобразовать контекст в текст для LLM."""
        parts = []

        if self.setting:
            parts.append(f"УСЛОВИЯ: {self.setting}")

        parts.append(f"ПАЦИЕНТ: {self.sex}, {self.age} лет")

        if self.chronic_diagnoses:
            diags = "; ".join(
                f"{d.name} ({d.code})" for d in self.chronic_diagnoses
            )
            parts.append(f"ХРОНИЧЕСКИЕ ЗАБОЛЕВАНИЯ: {diags}")

        if self.current_medications:
            meds = "; ".join(
                f"{m.name} {m.dosage} {m.frequency}"
                for m in self.current_medications
            )
            parts.append(f"ТЕКУЩИЕ ПРЕПАРАТЫ: {meds}")

        if self.allergies:
            parts.append(f"АЛЛЕРГИИ: {', '.join(self.allergies)}")

        if self.recent_visits:
            n_visits = len(self.recent_visits)
            last = self.recent_visits[0]
            parts.append(
                f"ИСТОРИЯ ОБРАЩЕНИЙ: {n_visits} за последний год. "
                f"Последнее: {last.date} — {last.complaints}"
            )

        if self.recent_labs:
            critical = [l for l in self.recent_labs if l.is_critical]
            if critical:
                labs = "; ".join(
                    f"{l.test_name}: {l.value} {l.unit} (норма {l.reference_range})"
                    for l in critical
                )
                parts.append(f"КРИТИЧЕСКИЕ ЛАБОРАТОРНЫЕ ПОКАЗАТЕЛИ: {labs}")

        parts.append(f"ТЕКУЩИЕ ЖАЛОБЫ: {self.current_complaints}")

        if self.current_vitals:
            vitals = ", ".join(
                f"{k}: {v}" for k, v in self.current_vitals.items()
            )
            parts.append(f"ВИТАЛЬНЫЕ ПОКАЗАТЕЛИ: {vitals}")

        if self.current_examination:
            parts.append(f"ОСМОТР: {self.current_examination}")

        if self.current_imaging:
            parts.append(f"ДАННЫЕ ВИЗУАЛИЗАЦИИ: {self.current_imaging}")

        if self.current_doctor_assessment:
            parts.append(f"ОЦЕНКА ВРАЧА: {self.current_doctor_assessment}")

        return "\n".join(parts)
