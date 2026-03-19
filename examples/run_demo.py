"""
MedSentinel — Демонстрация работы системы.

Три кейса:
1. Инсульт (demo_001) — система ДОЛЖНА сработать. Врач ошибочно ставит
   "гипертонический криз" при наличии гемипареза и дизартрии у пациентки
   с фибрилляцией предсердий. Заключение КТ не поступило.

2. Бабушка-паникёрша (demo_002) — система должна МОЛЧАТЬ. Типичное обращение
   пациентки с хронической гипертензией и тревожностью, 5-й раз за 2 месяца.

3. Сепсис (demo_003) — система ДОЛЖНА сработать. Врач недооценивает тяжесть:
   гипотензия + тахикардия + лейкоцитоз + лактат 4.1 + прокальцитонин 8.5
   = сепсис, а не просто "инфицированная рана".

Запуск:
    python examples/run_demo.py
    python examples/run_demo.py --case demo_001
    python examples/run_demo.py --no-llm          # без LLM, покажет что будет отправлено
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

# Добавляем корень проекта в путь
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medsentinel.config import Config, LLMConfig, ConnectorConfig, AlertConfig
from medsentinel.connectors.csv_demo import CSVDemoConnector
from medsentinel.core.analyzer import Analyzer, SYSTEM_PROMPT
from medsentinel.core.context import PatientContext
from medsentinel.notifiers.log import LogNotifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("medsentinel.demo")


CASES = {
    "demo_001": {
        "name": "Инсульт (пропущенный)",
        "expected": "АЛЕРТ — критическое состояние",
    },
    "demo_002": {
        "name": "Гипертония (хроническая, не критичная)",
        "expected": "ТИШИНА — не критично",
    },
    "demo_003": {
        "name": "Сепсис (недооценённый)",
        "expected": "АЛЕРТ — критическое состояние",
    },
}


async def run_case_no_llm(connector: CSVDemoConnector, patient_id: str) -> None:
    """Показать что видит система, без вызова LLM."""
    ctx = await connector.get_patient_context(patient_id)
    prompt = ctx.to_prompt()

    case = CASES[patient_id]
    print(f"\n{'='*60}")
    print(f"КЕЙС: {case['name']}")
    print(f"Ожидание: {case['expected']}")
    print(f"{'='*60}")
    print(f"\nДанные, которые система отправит в LLM:\n")
    print(prompt)
    print(f"\n{'='*60}")


async def run_case_with_llm(
    analyzer: Analyzer,
    notifier: LogNotifier,
    connector: CSVDemoConnector,
    patient_id: str,
) -> None:
    """Полный прогон: загрузка данных → LLM → алерт."""
    ctx = await connector.get_patient_context(patient_id)

    case = CASES[patient_id]
    print(f"\n{'='*60}")
    print(f"КЕЙС: {case['name']}")
    print(f"Ожидание: {case['expected']}")
    print(f"{'='*60}")

    alert = await analyzer.analyze(ctx)

    if alert:
        await notifier.send(alert)
    else:
        print(f"\n  ✓ Система молчит. Критических состояний не обнаружено.\n")


async def main():
    parser = argparse.ArgumentParser(description="MedSentinel демо")
    parser.add_argument(
        "--case",
        choices=list(CASES.keys()),
        help="Запустить конкретный кейс (по умолчанию — все)",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Показать данные без вызова LLM (для проверки контекста)",
    )
    parser.add_argument(
        "--model",
        default="llama3.1:8b",
        help="Модель Ollama (по умолчанию: llama3.1:8b)",
    )
    parser.add_argument(
        "--endpoint",
        default="http://localhost:11434",
        help="Адрес Ollama (по умолчанию: http://localhost:11434)",
    )
    args = parser.parse_args()

    demo_data_path = str(Path(__file__).resolve().parent.parent / "demo_data")
    connector = CSVDemoConnector(demo_data_path)

    cases_to_run = [args.case] if args.case else list(CASES.keys())

    if args.no_llm:
        print("\n🔍 Режим без LLM — показываем данные пациентов\n")
        for case_id in cases_to_run:
            await run_case_no_llm(connector, case_id)
        return

    # С LLM
    from medsentinel.llm.ollama import OllamaLLM

    llm_config = LLMConfig(model=args.model, endpoint=args.endpoint)
    llm = OllamaLLM(llm_config)

    # Проверяем доступность Ollama
    if not await llm.health_check():
        print(f"\n❌ Ollama недоступна по адресу {args.endpoint}")
        print(f"   Убедитесь что Ollama запущена: ollama serve")
        print(f"   И модель скачана: ollama pull {args.model}")
        print(f"\n   Или запустите без LLM: python examples/run_demo.py --no-llm\n")
        return

    config = Config(
        llm=llm_config,
        alert=AlertConfig(severity_threshold="critical"),
    )
    analyzer = Analyzer(llm=llm, config=config)
    notifier = LogNotifier(log_path="./demo_alerts.log")

    print(f"\n🏥 MedSentinel — демонстрация")
    print(f"   Модель: {args.model}")
    print(f"   Кейсов: {len(cases_to_run)}\n")

    for case_id in cases_to_run:
        await run_case_with_llm(analyzer, notifier, connector, case_id)

    print(f"\nЛог алертов сохранён в demo_alerts.log")


if __name__ == "__main__":
    asyncio.run(main())
