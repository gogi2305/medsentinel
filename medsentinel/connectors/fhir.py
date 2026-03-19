"""
FHIR-коннектор для МИС, поддерживающих стандарт HL7 FHIR.

ЗАГЛУШКА — требует реализации под конкретную МИС.

FHIR (Fast Healthcare Interoperability Resources) — международный стандарт
обмена медицинскими данными. Поддерживается многими современными МИС.

Для работы нужно:
1. Получить endpoint FHIR-сервера вашей МИС
2. Получить токен авторизации
3. Адаптировать маппинг ресурсов под вашу реализацию

Ресурсы FHIR, которые использует MedSentinel:
- Patient — базовые данные пациента
- Condition — диагнозы (хронические и текущие)
- MedicationRequest — назначенные препараты
- AllergyIntolerance — аллергии
- Observation — лабораторные результаты, витальные показатели
- Encounter — визиты/обращения
- DiagnosticReport — заключения по снимкам
"""

from __future__ import annotations

import httpx

from medsentinel.config import ConnectorConfig
from medsentinel.connectors.base import BaseConnector
from medsentinel.core.context import (
    Diagnosis,
    LabResult,
    Medication,
    PatientContext,
    Visit,
)


class FHIRConnector(BaseConnector):
    """
    Коннектор к МИС через FHIR API.

    TODO: Это заглушка. Реализуйте маппинг под вашу МИС.
    """

    def __init__(self, config: ConnectorConfig):
        self.endpoint = (config.endpoint or "").rstrip("/")
        self.auth_token = config.auth_token

    def _headers(self) -> dict:
        h = {"Accept": "application/fhir+json"}
        if self.auth_token:
            h["Authorization"] = f"Bearer {self.auth_token}"
        return h

    async def get_patient_context(self, patient_id: str) -> PatientContext:
        """
        Собирает контекст из FHIR-ресурсов.

        Последовательность:
        1. GET /Patient/{id} — возраст, пол
        2. GET /Condition?patient={id} — диагнозы
        3. GET /MedicationRequest?patient={id} — препараты
        4. GET /AllergyIntolerance?patient={id} — аллергии
        5. GET /Observation?patient={id}&category=laboratory — анализы
        6. GET /Observation?patient={id}&category=vital-signs — витальные
        7. GET /Encounter?patient={id}&_sort=-date&_count=10 — визиты
        8. GET /DiagnosticReport?patient={id}&_sort=-date&_count=5 — снимки
        """
        raise NotImplementedError(
            "FHIR-коннектор требует реализации под конкретную МИС. "
            "См. документацию FHIR R4: https://www.hl7.org/fhir/ "
            "и адаптируйте маппинг ресурсов."
        )

    async def get_current_visit_data(self, patient_id: str, visit_id: str) -> dict:
        raise NotImplementedError("Реализуйте под вашу МИС.")

    async def health_check(self) -> bool:
        if not self.endpoint:
            return False
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{self.endpoint}/metadata",
                    headers=self._headers(),
                )
                return resp.status_code == 200
        except Exception:
            return False
