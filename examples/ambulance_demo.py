"""
MedSentinel — Демонстрация скорой помощи с маршрутизацией.

Сценарий: фельдшер приехал на вызов. Мужчина 58 лет, жена говорит
«язык заплетается, рука не слушается». Фельдшер думает — гипертонический
криз, везёт в ближайшую ЦРБ.

Но система видит:
- Фибрилляция предсердий в анамнезе (из базы)
- FAST-тест положительный (из осмотра фельдшера)
- Гемипарез + дизартрия + асимметрия лица
= кардиоэмболический инсульт с высокой вероятностью

Система:
1. Алерт фельдшеру: «Признаки инсульта! Терапевтическое окно!»
2. АВТОМАТИЧЕСКИ отправляет данные дежурному неврологу
   в ближайший сосудистый центр
3. Фельдшер меняет маршрут — везёт в сосудистый центр,
   где невролог уже готовится

Запуск:
    python examples/ambulance_demo.py
    python examples/ambulance_demo.py --no-llm
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medsentinel.config import Config, LLMConfig, AlertConfig
from medsentinel.connectors.csv_demo import CSVDemoConnector
from medsentinel.core.analyzer import Analyzer
from medsentinel.core.dispatcher import Dispatcher, Specialist
from medsentinel.notifiers.log import LogNotifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)


async def run_demo(use_llm: bool = True, model: str = "llama3.1:8b", endpoint: str = "http://localhost:11434"):

    demo_data = str(Path(__file__).resolve().parent.parent / "demo_data")
    connector = CSVDemoConnector(demo_data)

    # --- Настроим диспетчера с демо-специалистами ---
    on_duty_specialists = [
        Specialist(
            name="Петров И.В.",
            specialty="невролог",
            facility="Сосудистый центр БСМП",
            contact="neuro_duty@bsmp.local",
            contact_type="email",
        ),
        Specialist(
            name="Сидорова А.А.",
            specialty="кардиолог",
            facility="Кардиоцентр ОКБ",
            contact="cardio_duty@okb.local",
            contact_type="email",
        ),
        Specialist(
            name="Козлов Д.М.",
            specialty="реаниматолог",
            facility="БСМП, реанимация",
            contact="icu_duty@bsmp.local",
            contact_type="email",
        ),
    ]

    dispatcher = Dispatcher(specialists=on_duty_specialists)
    notifier = LogNotifier(log_path="./ambulance_alerts.log")

    # --- Загружаем данные пациента ---
    ctx = await connector.get_patient_context("demo_ambulance_001")

    print("\n" + "=" * 70)
    print("🚑 MEDSENTINEL — ДЕМО: СКОРАЯ ПОМОЩЬ С МАРШРУТИЗАЦИЕЙ")
    print("=" * 70)

    print(f"\n📋 ВЫЗОВ: мужчина {ctx.age} лет")
    print(f"   Жалобы: {ctx.current_complaints[:100]}...")
    print(f"   Фельдшер: {ctx.current_doctor_assessment}")

    if not use_llm:
        print(f"\n📝 Данные, которые система отправит в LLM:\n")
        print(ctx.to_prompt())
        print(f"\n{'='*70}")
        print("(Запустите без --no-llm для полной демонстрации с LLM)")
        return

    # --- Подключаем LLM ---
    from medsentinel.llm.ollama import OllamaLLM

    llm_config = LLMConfig(model=model, endpoint=endpoint)
    llm = OllamaLLM(llm_config)

    if not await llm.health_check():
        print(f"\n❌ Ollama недоступна по адресу {endpoint}")
        print(f"   Запустите: ollama serve && ollama pull {model}")
        print(f"   Или: python examples/ambulance_demo.py --no-llm\n")
        return

    config = Config(llm=llm_config, alert=AlertConfig(severity_threshold="critical"))
    analyzer = Analyzer(llm=llm, config=config)

    print(f"\n⏳ Анализ данных пациента...")
    alert = await analyzer.analyze(ctx)

    if not alert:
        print(f"\n  ✓ Система молчит. Критических состояний не обнаружено.")
        print(f"  (Ожидалось: АЛЕРТ — инсульт)")
        return

    # --- Шаг 1: Уведомление фельдшеру ---
    print(f"\n📱 ШАГ 1: УВЕДОМЛЕНИЕ ФЕЛЬДШЕРУ")
    await notifier.send(alert)

    # --- Шаг 2: Автоотправка дежурному специалисту ---
    print(f"\n📤 ШАГ 2: АВТОМАТИЧЕСКАЯ ОТПРАВКА ДЕЖУРНОМУ СПЕЦИАЛИСТУ")
    routing = await dispatcher.dispatch(
        alert=alert,
        patient_context_summary=ctx.to_prompt(),
    )

    # --- Итог ---
    print(f"\n{'='*70}")
    print(f"📊 ИТОГ МАРШРУТИЗАЦИИ:")
    print(f"   Специалист: {routing.target_specialty}")
    print(f"   Учреждение: {routing.target_facility or 'не определено'}")
    print(f"   Уведомлены: {', '.join(routing.specialists_notified) or 'никто'}")
    print(f"\n   → Фельдшер меняет маршрут: вместо ЦРБ → {routing.target_facility or 'сосудистый центр'}")
    print(f"   → Дежурный невролог уже готовится к приёму пациента")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MedSentinel — демо скорой помощи")
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--model", default="llama3.1:8b")
    parser.add_argument("--endpoint", default="http://localhost:11434")
    args = parser.parse_args()

    asyncio.run(run_demo(
        use_llm=not args.no_llm,
        model=args.model,
        endpoint=args.endpoint,
    ))
