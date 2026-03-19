# Как написать коннектор для своей МИС

MedSentinel работает с любой медицинской информационной системой.
Нужно лишь написать адаптер, который умеет вытащить данные пациента.

## Интерфейс

Наследуйтесь от `BaseConnector` и реализуйте 3 метода:

```python
from medsentinel.connectors.base import BaseConnector
from medsentinel.core.context import PatientContext, Diagnosis, Medication, LabResult, Visit


class MyMISConnector(BaseConnector):

    def __init__(self, config):
        # Подключение к вашей МИС (строка подключения, API endpoint, etc.)
        self.connection = ...

    async def get_patient_context(self, patient_id: str) -> PatientContext:
        """Собрать полный контекст пациента."""

        # 1. Получить базовые данные
        patient = await self._fetch_patient(patient_id)

        # 2. Собрать контекст
        return PatientContext(
            patient_id=patient_id,
            age=patient["age"],
            sex=patient["sex"],
            chronic_diagnoses=[
                Diagnosis(code=d["mkb"], name=d["name"], date=d["date"], is_chronic=True)
                for d in await self._fetch_chronic_diagnoses(patient_id)
            ],
            current_medications=[
                Medication(name=m["name"], dosage=m["dose"], frequency=m["freq"])
                for m in await self._fetch_medications(patient_id)
            ],
            allergies=await self._fetch_allergies(patient_id),
            recent_visits=[
                Visit(date=v["date"], complaints=v["complaints"])
                for v in await self._fetch_recent_visits(patient_id, limit=10)
            ],
            recent_labs=[
                LabResult(
                    test_name=l["name"], value=l["value"], unit=l["unit"],
                    reference_range=l["ref"], date=l["date"],
                    is_critical=l["value_numeric"] > l["upper_bound"] * 1.5
                        or l["value_numeric"] < l["lower_bound"] * 0.5,
                )
                for l in await self._fetch_recent_labs(patient_id)
            ],
            current_complaints=...,
            current_vitals=...,
            current_examination=...,
            current_imaging=...,
            current_doctor_assessment=...,
        )

    async def get_current_visit_data(self, patient_id: str, visit_id: str) -> dict:
        """Данные текущего визита."""
        ...

    async def health_check(self) -> bool:
        """Проверить доступность МИС."""
        try:
            # Пинг вашей МИС
            return True
        except:
            return False
```

## Что важно при написании коннектора

### Хронические vs острые диагнозы
Пометьте `is_chronic=True` для хронических заболеваний. Это критически важно —
система должна отличать "у пациента всегда давление 150" от "давление 150 впервые".

### Критичные анализы
Пометьте `is_critical=True` для показателей, которые значительно выходят за норму.
Примерное правило: > 1.5× верхней границы или < 0.5× нижней границы.
Только критичные анализы попадут в промпт для LLM.

### История обращений
Подтягивайте последние 10-20 визитов. Это помогает системе понять паттерн:
частые обращения с одними жалобами = хроник, не нужно бить тревогу.

### Данные визуализации
Поле `current_imaging` — текстовое описание результатов КТ/МРТ/рентгена.
Если заключение рентгенолога не поступило — так и пишите:
"КТ выполнена. Заключение НЕ ПОСТУПИЛО." Это сигнал для системы.

## Примеры коннекторов

| МИС | Файл | Статус |
|-----|------|--------|
| Demo (JSON-файлы) | `connectors/csv_demo.py` | ✅ Готов |
| FHIR R4 | `connectors/fhir.py` | 🔧 Заглушка |
| ЕМИАС | — | Нужен волонтёр |
| МедИнфо | — | Нужен волонтёр |
| OpenMRS | — | Нужен волонтёр |
| Самописная МИС | — | Используйте `csv_demo.py` как шаблон |

## Тестирование коннектора

```python
# tests/test_my_connector.py
import pytest
from my_connector import MyMISConnector

@pytest.mark.asyncio
async def test_loads_patient():
    conn = MyMISConnector(config=...)
    ctx = await conn.get_patient_context("patient_123")
    assert ctx.age > 0
    assert ctx.current_complaints != ""
```

## Отправьте PR

Написали коннектор — отправьте Pull Request. Даже если он работает только
с вашей конкретной МИС, он может помочь другим как пример.
