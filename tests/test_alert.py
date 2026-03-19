"""Тесты парсинга ответов LLM."""

import pytest

from medsentinel.core.alert import Alert, Severity, parse_llm_response


def test_parse_critical_alert():
    raw = '''{
        "severity": "critical",
        "title": "Признаки ишемического инсульта",
        "explanation": "Левосторонний гемипарез и дизартрия у пациентки с фибрилляцией предсердий",
        "recommended_actions": ["Срочная консультация невролога", "КТ-перфузия"],
        "time_window": "Терапевтическое окно 4 часа",
        "confidence": 0.92
    }'''

    alert = parse_llm_response(raw, patient_id="test_001")

    assert alert is not None
    assert alert.severity == Severity.CRITICAL
    assert alert.confidence == 0.92
    assert len(alert.recommended_actions) == 2
    assert alert.patient_id == "test_001"


def test_parse_none_severity():
    raw = '{"severity": "none"}'
    alert = parse_llm_response(raw)
    assert alert is None


def test_parse_garbage():
    raw = "Это не JSON вообще"
    alert = parse_llm_response(raw)
    assert alert is None


def test_parse_json_with_markdown_wrapper():
    """LLM иногда оборачивает JSON в markdown."""
    raw = '''```json
    {"severity": "high", "title": "Тест", "explanation": "Тест", "recommended_actions": [], "confidence": 0.7}
    ```'''

    alert = parse_llm_response(raw)
    assert alert is not None
    assert alert.severity == Severity.HIGH


def test_format_for_doctor():
    alert = Alert(
        severity=Severity.CRITICAL,
        title="Признаки инсульта",
        explanation="Гемипарез + дизартрия",
        recommended_actions=["Невролог", "КТ-перфузия"],
        time_window="4 часа",
        confidence=0.9,
        patient_id="test",
    )

    text = alert.format_for_doctor()
    assert "КРИТИЧЕСКОЕ" in text
    assert "Признаки инсульта" in text
    assert "Невролог" in text
    assert "90%" in text
