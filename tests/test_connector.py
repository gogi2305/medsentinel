"""Тесты демо-коннектора."""

import pytest

from medsentinel.connectors.csv_demo import CSVDemoConnector


@pytest.fixture
def connector():
    import os
    demo_path = os.path.join(os.path.dirname(__file__), "..", "demo_data")
    return CSVDemoConnector(demo_path)


@pytest.mark.asyncio
async def test_load_stroke_case(connector):
    ctx = await connector.get_patient_context("demo_001")
    assert ctx.age == 62
    assert ctx.sex == "Ж"
    assert len(ctx.chronic_diagnoses) == 2
    assert any("I48" in d.code for d in ctx.chronic_diagnoses)
    assert "слабость" in ctx.current_complaints.lower()


@pytest.mark.asyncio
async def test_load_hypertension_case(connector):
    ctx = await connector.get_patient_context("demo_002")
    assert ctx.age == 74
    assert len(ctx.recent_visits) >= 5  # частые обращения


@pytest.mark.asyncio
async def test_load_sepsis_case(connector):
    ctx = await connector.get_patient_context("demo_003")
    assert ctx.age == 45
    critical_labs = [l for l in ctx.recent_labs if l.is_critical]
    assert len(critical_labs) >= 4  # лейкоциты, СРБ, лактат, прокальцитонин


@pytest.mark.asyncio
async def test_nonexistent_patient(connector):
    with pytest.raises(FileNotFoundError):
        await connector.get_patient_context("nonexistent")
