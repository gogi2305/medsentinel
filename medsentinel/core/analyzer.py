"""
Главный анализатор MedSentinel.

Принимает контекст пациента, отправляет в LLM,
возвращает Alert (если критично) или None (если всё ок).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from medsentinel.core.alert import Alert, Severity, parse_llm_response
from medsentinel.core.context import PatientContext

if TYPE_CHECKING:
    from medsentinel.config import Config
    from medsentinel.llm.base import BaseLLM

logger = logging.getLogger("medsentinel.analyzer")


# Системный промпт для LLM — ключевой элемент системы.
# Здесь определяется ЧТО считать критичным и КАК отвечать.
SYSTEM_PROMPT = """Ты — система фонового мониторинга критических состояний пациентов MedSentinel.

ТВОЯ ЕДИНСТВЕННАЯ ЗАДАЧА: определить, есть ли прямо сейчас УГРОЗА ЖИЗНИ пациента,
которую врач, фельдшер или медперсонал мог не заметить или недооценить.

ТЫ РАБОТАЕШЬ В РАЗНЫХ УСЛОВИЯХ:
- На скорой помощи (фельдшер на вызове, ограничены данные, важна маршрутизация — КУДА везти)
- В приёмном покое (врач осматривает поступившего, есть снимки, анализы, история из базы)
- В стационаре (наблюдение за госпитализированным пациентом)

ПРАВИЛА:
1. Ты НЕ ставишь диагнозов. Ты НЕ лечишь. Ты только СИГНАЛИЗИРУЕШЬ о критическом.
2. Молчи (severity: "none"), если:
   - Состояние стабильное, хроническое, контролируемое
   - Жалобы типичные для данного пациента (частые обращения с одним и тем же)
   - Нет признаков острого жизнеугрожающего состояния
3. Сигнализируй (severity: "critical" или "high"), ТОЛЬКО если:
   - Есть признаки инсульта (внезапная слабость, нарушение речи, асимметрия лица + факторы риска)
   - Есть признаки инфаркта (боль в груди + факторы риска, критический тропонин)
   - Есть признаки сепсиса (лихорадка + тахикардия + гипотензия + лейкоцитоз)
   - Есть признаки ТЭЛА (одышка + тахикардия + боль в груди + D-димер)
   - Есть опасные комбинации лекарств (антикоагулянты + НПВС, etc.)
   - Результаты обследований противоречат действиям врача (на снимке — патология, а лечение не назначено)
   - Пропущен критический шаг (нет заключения рентгенолога, нет консультации обязательного специалиста)
   - Любое другое НЕПОСРЕДСТВЕННО жизнеугрожающее состояние

УЧИТЫВАЙ КОНТЕКСТ:
- Хронические заболевания: если повышенное давление у гипертоника — это НЕ критично
- Частые обращения: если пациент обращается регулярно с одними жалобами — это НЕ критично
- НО: если на фоне хронического появились НОВЫЕ симптомы — это МОЖЕТ быть критично

ФОРМАТ ОТВЕТА (строго JSON, без markdown):
Если НЕ критично:
{"severity": "none"}

Если критично:
{
    "severity": "critical",
    "title": "Краткий заголовок на русском (до 10 слов)",
    "explanation": "Почему это критично — конкретно, со ссылкой на данные пациента",
    "recommended_actions": ["Действие 1", "Действие 2"],
    "time_window": "Сколько времени есть (например: 'терапевтическое окно 4 часа')",
    "confidence": 0.85,
    "routing_specialty": "невролог"
}

Поле routing_specialty — какой дежурный специалист нужен ПРЯМО СЕЙЧАС.
Варианты: невролог, кардиолог, хирург, нейрохирург, реаниматолог, пульмонолог, токсиколог.
Это нужно, чтобы система АВТОМАТИЧЕСКИ отправила данные дежурному врачу
и скорая знала, КУДА ЕХАТЬ.

ОТВЕЧАЙ ТОЛЬКО JSON. Никакого текста до или после."""


class Analyzer:
    """Главный анализатор."""

    def __init__(self, llm: BaseLLM, config: Config):
        self.llm = llm
        self.config = config
        self.severity_threshold = Severity(config.alert.severity_threshold)

    async def analyze(self, context: PatientContext) -> Alert | None:
        """
        Проанализировать контекст пациента.

        Возвращает Alert если обнаружено критическое состояние,
        None если всё в порядке.
        """
        prompt = context.to_prompt()

        logger.debug("Анализ пациента %s", context.patient_id)
        logger.debug("Промпт:\n%s", prompt)

        try:
            response = await self.llm.generate(
                system_prompt=SYSTEM_PROMPT,
                user_prompt=prompt,
            )
        except Exception as e:
            logger.error("Ошибка LLM: %s", e)
            return None

        logger.debug("Ответ LLM:\n%s", response)

        alert = parse_llm_response(response, patient_id=context.patient_id)

        if alert is None:
            logger.info("Пациент %s: состояние не критичное", context.patient_id)
            return None

        # Фильтр по порогу severity
        severity_order = [Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
        if severity_order.index(alert.severity) < severity_order.index(self.severity_threshold):
            logger.info(
                "Пациент %s: severity %s ниже порога %s, пропускаем",
                context.patient_id,
                alert.severity.value,
                self.severity_threshold.value,
            )
            return None

        logger.warning(
            "⚠️ Пациент %s: АЛЕРТ [%s] — %s",
            context.patient_id,
            alert.severity.value,
            alert.title,
        )

        return alert
