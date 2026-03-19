"""Тесты контекста пациента и обезличивания."""

import pytest

from medsentinel.core.context import (
    Diagnosis,
    LabResult,
    Medication,
    PatientContext,
)
from medsentinel.llm.api_proxy import _anonymize


class TestPatientContext:

    def test_to_prompt_basic(self):
        ctx = PatientContext(
            patient_id="test",
            age=62,
            sex="Ж",
            current_complaints="Головная боль, слабость в левой руке",
        )
        prompt = ctx.to_prompt()
        assert "62 лет" in prompt
        assert "Головная боль" in prompt

    def test_to_prompt_with_history(self):
        ctx = PatientContext(
            patient_id="test",
            age=62,
            sex="Ж",
            chronic_diagnoses=[
                Diagnosis(code="I48", name="Фибрилляция предсердий", date="2019-03-15", is_chronic=True),
            ],
            current_medications=[
                Medication(name="Варфарин", dosage="5 мг", frequency="1 р/д"),
            ],
            allergies=["Пенициллин"],
            current_complaints="Слабость в руке",
        )
        prompt = ctx.to_prompt()
        assert "Фибрилляция" in prompt
        assert "Варфарин" in prompt
        assert "Пенициллин" in prompt

    def test_to_prompt_critical_labs(self):
        ctx = PatientContext(
            patient_id="test",
            age=45,
            sex="М",
            recent_labs=[
                LabResult(
                    test_name="Лактат",
                    value="4.1",
                    unit="ммоль/л",
                    reference_range="0.5-2.2",
                    date="2023-05-12",
                    is_critical=True,
                ),
                LabResult(
                    test_name="Глюкоза",
                    value="5.0",
                    unit="ммоль/л",
                    reference_range="3.3-5.5",
                    date="2023-05-12",
                    is_critical=False,
                ),
            ],
            current_complaints="Лихорадка",
        )
        prompt = ctx.to_prompt()
        assert "Лактат" in prompt
        # Некритичные анализы не попадают в промпт
        assert "Глюкоза" not in prompt


class TestAnonymize:

    def test_anonymize_fio(self):
        text = "Пациент Иванов Иван Иванович поступил"
        result = _anonymize(text)
        assert "Иванов" not in result
        assert "[ФИО]" in result

    def test_anonymize_phone(self):
        text = "Телефон: +7 (999) 123-45-67"
        result = _anonymize(text)
        assert "999" not in result
        assert "[ТЕЛЕФОН]" in result

    def test_anonymize_snils(self):
        text = "СНИЛС: 123-456-789 01"
        result = _anonymize(text)
        assert "123-456-789" not in result

    def test_preserves_medical_data(self):
        """Медицинские данные НЕ должны удаляться."""
        text = "Диагноз: I48 Фибрилляция предсердий. Варфарин 5 мг."
        result = _anonymize(text)
        assert "Фибрилляция" in result
        assert "Варфарин" in result
        assert "I48" in result
