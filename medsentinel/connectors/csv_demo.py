"""
Демо-коннектор: загружает данные пациентов из CSV/JSON-файлов.

Используется для тестирования без подключения к реальной МИС.
"""

from __future__ import annotations

import json
from pathlib import Path

from medsentinel.connectors.base import BaseConnector
from medsentinel.core.context import (
    Diagnosis,
    LabResult,
    Medication,
    PatientContext,
    Visit,
)


class CSVDemoConnector(BaseConnector):
    """Загружает данные пациентов из JSON-файлов в указанной директории."""

    def __init__(self, data_path: str):
        self.data_path = Path(data_path)

    async def get_patient_context(self, patient_id: str) -> PatientContext:
        file_path = self.data_path / f"{patient_id}.json"

        if not file_path.exists():
            raise FileNotFoundError(
                f"Данные пациента {patient_id} не найдены: {file_path}"
            )

        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)

        return PatientContext(
            patient_id=data["patient_id"],
            age=data["age"],
            sex=data["sex"],
            chronic_diagnoses=[
                Diagnosis(**d) for d in data.get("chronic_diagnoses", [])
            ],
            current_medications=[
                Medication(**m) for m in data.get("current_medications", [])
            ],
            allergies=data.get("allergies", []),
            recent_visits=[
                Visit(**v) for v in data.get("recent_visits", [])
            ],
            recent_labs=[
                LabResult(**l) for l in data.get("recent_labs", [])
            ],
            current_complaints=data.get("current_complaints", ""),
            current_vitals=data.get("current_vitals", {}),
            current_examination=data.get("current_examination", ""),
            current_imaging=data.get("current_imaging", ""),
            current_doctor_assessment=data.get("current_doctor_assessment", ""),
            setting=data.get("setting", ""),
        )

    async def get_current_visit_data(self, patient_id: str, visit_id: str) -> dict:
        ctx = await self.get_patient_context(patient_id)
        return {
            "complaints": ctx.current_complaints,
            "vitals": ctx.current_vitals,
            "examination": ctx.current_examination,
        }

    async def health_check(self) -> bool:
        return self.data_path.exists()
