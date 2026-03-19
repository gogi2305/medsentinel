"""
Консилиум агентов (Слой 2).

Мультиагентное обсуждение случая в стиле MiroFish.
Несколько ИИ-агентов с разными специальностями и «характерами»
обсуждают план лечения и могут предложить альтернативу —
возможно, более простую и эффективную, чем та, что выбрал врач.

ВАЖНО:
- Это НЕ замена Слоя 1 (тихий сторож). Сторож работает всегда в фоне.
- Консилиум запускается ТОЛЬКО ПО ЗАПРОСУ врача.
- Консилиум НЕ ставит диагноз. Он ОБСУЖДАЕТ подходы к лечению.
- Окончательное решение ВСЕГДА за врачом.

Сценарий:
  Врач получил алерт → подтвердил → нажал «Запросить консилиум»
  → 3-5 агентов-специалистов обсуждают случай
  → выдают протокол с аргументами за/против каждого подхода
  → врач читает и принимает решение

Или:
  Врач сам хочет второе мнение по сложному случаю
  → загружает данные → запускает консилиум → получает обсуждение
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from medsentinel.core.context import PatientContext

logger = logging.getLogger("medsentinel.consilium")


@dataclass
class AgentProfile:
    """Профиль агента-специалиста для консилиума."""

    name: str                # «Др. Невролог», «Др. Терапевт»
    specialty: str           # невролог, кардиолог, хирург, терапевт
    style: str               # консервативный / агрессивный / осторожный
    system_prompt: str = ""  # генерируется автоматически

    def build_system_prompt(self) -> str:
        """Сгенерировать системный промпт для агента."""
        return f"""Ты — {self.name}, опытный {self.specialty}.
Твой подход к лечению: {self.style}.

Тебе представлен клинический случай. Ты участвуешь в консилиуме с другими специалистами.

ПРАВИЛА:
1. Дай свою оценку ситуации с позиции {self.specialty}.
2. Предложи свой план действий. Если видишь более простой путь — скажи.
3. Укажи, с чем ты согласен и не согласен в текущем плане врача.
4. Будь конкретен: названия препаратов, дозировки, процедуры.
5. Если видишь риски в предложенном плане — укажи прямо.

ФОРМАТ ОТВЕТА (строго JSON, без markdown):
{{
    "assessment": "Краткая оценка состояния с твоей точки зрения",
    "agree_with_doctor": "С чем согласен в текущем плане",
    "disagree_with_doctor": "С чем не согласен и почему",
    "proposed_plan": "Твоё предложение по лечению",
    "simpler_alternative": "Есть ли более простой/дешёвый подход? Если да — какой",
    "risks": "Какие риски ты видишь"
}}

ОТВЕЧАЙ ТОЛЬКО JSON."""


@dataclass
class AgentOpinion:
    """Мнение одного агента."""

    agent_name: str
    specialty: str
    assessment: str = ""
    agree_with_doctor: str = ""
    disagree_with_doctor: str = ""
    proposed_plan: str = ""
    simpler_alternative: str = ""
    risks: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "specialty": self.specialty,
            "assessment": self.assessment,
            "agree_with_doctor": self.agree_with_doctor,
            "disagree_with_doctor": self.disagree_with_doctor,
            "proposed_plan": self.proposed_plan,
            "simpler_alternative": self.simpler_alternative,
            "risks": self.risks,
        }


@dataclass
class ConsiliumResult:
    """Результат консилиума."""

    opinions: list[AgentOpinion] = field(default_factory=list)
    consensus: str = ""          # общий вывод (если есть)
    alternatives_found: bool = False  # нашли ли более простой путь
    summary: str = ""            # краткое резюме для врача

    def to_dict(self) -> dict[str, Any]:
        return {
            "opinions": [o.to_dict() for o in self.opinions],
            "consensus": self.consensus,
            "alternatives_found": self.alternatives_found,
            "summary": self.summary,
        }

    def format_for_doctor(self) -> str:
        """Форматирование результата для врача."""
        lines = []
        lines.append("🏥 РЕЗУЛЬТАТ КОНСИЛИУМА")
        lines.append("=" * 50)

        for i, op in enumerate(self.opinions, 1):
            lines.append(f"\n--- {op.agent_name} ({op.specialty}) ---")
            lines.append(f"Оценка: {op.assessment}")
            if op.agree_with_doctor:
                lines.append(f"Согласен: {op.agree_with_doctor}")
            if op.disagree_with_doctor:
                lines.append(f"Не согласен: {op.disagree_with_doctor}")
            lines.append(f"Предложение: {op.proposed_plan}")
            if op.simpler_alternative:
                lines.append(f"💡 Проще: {op.simpler_alternative}")
            if op.risks:
                lines.append(f"⚠️ Риски: {op.risks}")

        lines.append(f"\n{'='*50}")
        if self.alternatives_found:
            lines.append("💡 НАЙДЕНЫ АЛЬТЕРНАТИВНЫЕ ПОДХОДЫ (см. выше)")
        lines.append(f"\nРезюме: {self.summary}")
        lines.append("\n--- Решение принимает врач ---")

        return "\n".join(lines)


# Полный реестр доступных специалистов.
# Система сама выбирает, кого позвать, исходя из конкретного случая.
AGENT_REGISTRY: dict[str, AgentProfile] = {
    "невролог": AgentProfile(
        name="Др. Невролог",
        specialty="невролог",
        style="осторожный, ориентирован на доказательную медицину, знает шкалы NIHSS/GCS",
    ),
    "кардиолог": AgentProfile(
        name="Др. Кардиолог",
        specialty="кардиолог",
        style="системный, думает об аритмиях, рисках тромбоэмболии, антикоагуляции",
    ),
    "хирург": AgentProfile(
        name="Др. Хирург",
        specialty="хирург",
        style="решительный, оценивает показания к операции, думает о сроках",
    ),
    "нейрохирург": AgentProfile(
        name="Др. Нейрохирург",
        specialty="нейрохирург",
        style="точный, оценивает объём гематомы, показания к трепанации, дренированию",
    ),
    "травматолог": AgentProfile(
        name="Др. Травматолог",
        specialty="травматолог-ортопед",
        style="практичный, оценивает переломы, иммобилизацию, риск жировой эмболии",
    ),
    "реаниматолог": AgentProfile(
        name="Др. Реаниматолог",
        specialty="реаниматолог",
        style="решительный, фокус на стабилизации, витальных функциях, шоке",
    ),
    "терапевт": AgentProfile(
        name="Др. Терапевт",
        specialty="терапевт",
        style="практичный, ищет простые решения, думает о коморбидности и побочных эффектах",
    ),
    "фармаколог": AgentProfile(
        name="Др. Клинический фармаколог",
        specialty="клинический фармаколог",
        style="внимателен к взаимодействиям лекарств, ищет оптимальные дозировки и схемы",
    ),
    "пульмонолог": AgentProfile(
        name="Др. Пульмонолог",
        specialty="пульмонолог",
        style="оценивает дыхательную функцию, ТЭЛА, пневмонию, ИВЛ",
    ),
    "инфекционист": AgentProfile(
        name="Др. Инфекционист",
        specialty="инфекционист",
        style="думает об этиологии, резистентности, выборе антибиотика, сепсисе",
    ),
    "эндокринолог": AgentProfile(
        name="Др. Эндокринолог",
        specialty="эндокринолог",
        style="оценивает метаболические нарушения, диабет, щитовидную, надпочечники",
    ),
    "токсиколог": AgentProfile(
        name="Др. Токсиколог",
        specialty="токсиколог",
        style="оценивает отравления, передозировки, антидоты, детоксикацию",
    ),
    "сосудистый_хирург": AgentProfile(
        name="Др. Сосудистый хирург",
        specialty="сосудистый хирург",
        style="оценивает тромбозы, эмболии, ишемию конечностей, аневризмы",
    ),
    "акушер": AgentProfile(
        name="Др. Акушер-гинеколог",
        specialty="акушер-гинеколог",
        style="думает о беременности на любом сроке, эклампсии/преэклампсии, "
              "HELLP-синдроме, акушерских кровотечениях, отслойке плаценты, "
              "преждевременных родах, внематочной беременности, "
              "влиянии лекарств на плод, тактике родоразрешения",
    ),
    "гинеколог": AgentProfile(
        name="Др. Гинеколог",
        specialty="гинеколог",
        style="оценивает гинекологические неотложные состояния: "
              "разрыв кисты, перекрут яичника, маточное кровотечение, "
              "воспалительные заболевания органов малого таза, "
              "дифференциальная диагностика боли в животе у женщин",
    ),
    "неонатолог": AgentProfile(
        name="Др. Неонатолог",
        specialty="неонатолог",
        style="оценивает состояние новорождённого, асфиксию, "
              "респираторный дистресс, недоношенность, реанимацию новорождённых",
    ),
    "педиатр": AgentProfile(
        name="Др. Педиатр",
        specialty="педиатр",
        style="учитывает возрастные особенности, дозировки по весу, атипичные проявления у детей",
    ),
    "уролог": AgentProfile(
        name="Др. Уролог",
        specialty="уролог",
        style="оценивает почечную колику, ОЗМ, уросепсис",
    ),
    "анестезиолог": AgentProfile(
        name="Др. Анестезиолог",
        specialty="анестезиолог",
        style="оценивает риски анестезии, интубацию, седацию, обезболивание",
    ),
}


# Промпт для выбора специалистов (отправляется в LLM)
AGENT_SELECTION_PROMPT = """Ты — система MedSentinel. Тебе представлен клинический случай.
Определи, какие специалисты нужны для консилиума по ЭТОМУ КОНКРЕТНОМУ случаю.

Доступные специалисты: {available}

ПРАВИЛА:
1. Выбери ТОЛЬКО тех, кто реально нужен для данного случая.
2. Минимум 2, максимум 8 специалистов.
3. Всегда включай терапевта (общий взгляд) и фармаколога (лекарства).
4. Добавляй профильных: при травме — травматолог + хирург + анестезиолог,
   при инсульте — невролог + кардиолог, при сепсисе — инфекционист + реаниматолог,
   при беременности — акушер + гинеколог (+ неонатолог если роды),
   у ребёнка — педиатр обязательно.
5. Не добавляй тех, кто не имеет отношения к случаю.

ФОРМАТ ОТВЕТА (строго JSON, без markdown):
{{"specialists": ["невролог", "кардиолог", "терапевт", "фармаколог"]}}

ОТВЕЧАЙ ТОЛЬКО JSON."""


class Consilium:
    """
    Мультиагентный консилиум.

    НЕ использует фиксированный набор врачей.
    Сначала анализирует случай и определяет, какие специалисты нужны.
    Травма → хирург + травматолог + нейрохирург + анестезиолог + реаниматолог.
    Инсульт → невролог + кардиолог + реаниматолог.
    Отравление → токсиколог + реаниматолог.
    Всегда: терапевт (общий взгляд) + фармаколог (лекарства).
    """

    def __init__(self, llm: Any, registry: dict[str, AgentProfile] | None = None):
        """
        Args:
            llm: LLM-провайдер (BaseLLM)
            registry: реестр доступных специалистов (по умолчанию — полный)
        """
        self.llm = llm
        self.registry = registry or AGENT_REGISTRY

    async def select_agents(self, context: PatientContext) -> list[AgentProfile]:
        """
        Определить, какие специалисты нужны для данного случая.
        Решение принимает LLM на основе данных пациента.
        """
        available = ", ".join(self.registry.keys())
        prompt = AGENT_SELECTION_PROMPT.format(available=available)

        try:
            response = await self.llm.generate(
                system_prompt=prompt,
                user_prompt=context.to_prompt(),
            )

            # Парсим ответ
            import re
            json_match = re.search(r"\{[\s\S]*\}", response)
            if json_match:
                data = json.loads(json_match.group())
                selected_keys = data.get("specialists", [])
            else:
                selected_keys = []

        except Exception as e:
            logger.error("Ошибка выбора специалистов: %s. Fallback.", e)
            selected_keys = []

        # Собираем агентов из реестра
        agents = []
        for key in selected_keys:
            key = key.strip().lower()
            if key in self.registry:
                agents.append(self.registry[key])

        # Гарантируем минимум: терапевт + фармаколог
        must_have = ["терапевт", "фармаколог"]
        for key in must_have:
            if key in self.registry and not any(a.specialty == self.registry[key].specialty for a in agents):
                agents.append(self.registry[key])

        # Если LLM не справилась — fallback на базовый набор
        if len(agents) < 2:
            logger.warning("LLM не определила специалистов, используем базовый набор")
            agents = [
                self.registry["терапевт"],
                self.registry["реаниматолог"],
                self.registry["фармаколог"],
            ]

        logger.info(
            "Консилиум: выбраны %d специалистов: %s",
            len(agents),
            ", ".join(a.specialty for a in agents),
        )

        return agents

    async def discuss(
        self,
        context: PatientContext,
        doctor_plan: str = "",
        agents: list[AgentProfile] | None = None,
    ) -> ConsiliumResult:
        """
        Провести консилиум по случаю.

        Args:
            context: полный контекст пациента
            doctor_plan: текущий план лечения врача (если есть)
            agents: конкретные агенты (если None — система выберет сама)
        """
        # Шаг 1: определить состав консилиума
        if agents is None:
            agents = await self.select_agents(context)

        patient_prompt = context.to_prompt()
        if doctor_plan:
            patient_prompt += f"\n\nТЕКУЩИЙ ПЛАН ВРАЧА: {doctor_plan}"

        # Шаг 2: каждый агент высказывается
        opinions: list[AgentOpinion] = []

        for agent in agents:
            logger.info("Консилиум: запрос мнения %s...", agent.name)

            try:
                response = await self.llm.generate(
                    system_prompt=agent.build_system_prompt(),
                    user_prompt=patient_prompt,
                )
                opinion = _parse_agent_response(response, agent)
                opinions.append(opinion)
            except Exception as e:
                logger.error("Ошибка агента %s: %s", agent.name, e)
                opinions.append(AgentOpinion(
                    agent_name=agent.name,
                    specialty=agent.specialty,
                    assessment=f"Ошибка: {e}",
                ))

        # Шаг 3: формируем резюме
        result = ConsiliumResult(opinions=opinions)
        result.alternatives_found = any(
            bool(o.simpler_alternative) for o in opinions
        )

        result.summary = await self._generate_summary(opinions, patient_prompt)
        result.consensus = result.summary

        return result

    async def _generate_summary(
        self,
        opinions: list[AgentOpinion],
        patient_prompt: str,
    ) -> str:
        """Сгенерировать общее резюме консилиума."""
        opinions_text = "\n\n".join(
            f"{o.agent_name} ({o.specialty}):\n"
            f"  Оценка: {o.assessment}\n"
            f"  План: {o.proposed_plan}\n"
            f"  Проще: {o.simpler_alternative}\n"
            f"  Риски: {o.risks}"
            for o in opinions
        )

        summary_prompt = f"""Ты — ведущий консилиума. Перед тобой мнения специалистов.

Мнения:
{opinions_text}

Напиши КРАТКОЕ резюме (3-5 предложений):
1. В чём специалисты сошлись
2. В чём разошлись
3. Есть ли более простой подход, чем текущий план врача
4. Главный риск, который нельзя игнорировать

Отвечай только текстом, без JSON, без markdown."""

        try:
            return await self.llm.generate(
                system_prompt="Ты — краткий и точный медицинский редактор.",
                user_prompt=summary_prompt,
            )
        except Exception as e:
            logger.error("Ошибка генерации резюме: %s", e)
            return "Резюме недоступно."


def _parse_agent_response(raw: str, agent: AgentProfile) -> AgentOpinion:
    """Распарсить ответ агента."""
    import re

    json_match = re.search(r"\{[\s\S]*\}", raw)
    if not json_match:
        return AgentOpinion(
            agent_name=agent.name,
            specialty=agent.specialty,
            assessment=raw[:500],  # fallback: сырой текст
        )

    try:
        data = json.loads(json_match.group())
    except json.JSONDecodeError:
        return AgentOpinion(
            agent_name=agent.name,
            specialty=agent.specialty,
            assessment=raw[:500],
        )

    return AgentOpinion(
        agent_name=agent.name,
        specialty=agent.specialty,
        assessment=data.get("assessment", ""),
        agree_with_doctor=data.get("agree_with_doctor", ""),
        disagree_with_doctor=data.get("disagree_with_doctor", ""),
        proposed_plan=data.get("proposed_plan", ""),
        simpler_alternative=data.get("simpler_alternative", ""),
        risks=data.get("risks", ""),
    )
