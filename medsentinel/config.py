"""Конфигурация MedSentinel."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "llama3.1:8b"
    endpoint: str = "http://localhost:11434"
    api_key: str | None = None
    anonymize: bool = True  # обезличивать данные перед отправкой в облако
    temperature: float = 0.1  # низкая — для стабильности решений
    max_tokens: int = 2048


@dataclass
class ConnectorConfig:
    type: str = "csv_demo"
    path: str = "./demo_data/"
    endpoint: str | None = None
    auth_token: str | None = None


@dataclass
class NotifierConfig:
    type: str = "log"
    log_path: str = "./alerts.log"
    smtp_host: str | None = None
    smtp_port: int = 587
    recipients: list[str] = field(default_factory=list)
    webhook_url: str | None = None


@dataclass
class AlertConfig:
    severity_threshold: str = "critical"  # critical / high / medium
    require_acknowledgment: bool = True
    log_path: str = "./alerts.log"


@dataclass
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    connector: ConnectorConfig = field(default_factory=ConnectorConfig)
    notifier: NotifierConfig = field(default_factory=NotifierConfig)
    alert: AlertConfig = field(default_factory=AlertConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> Config:
        """Загрузить конфигурацию из YAML-файла."""
        with open(path) as f:
            raw = yaml.safe_load(f) or {}

        # Подставить переменные окружения (${VAR_NAME})
        raw = _resolve_env_vars(raw)

        return cls(
            llm=LLMConfig(**raw.get("llm", {})),
            connector=ConnectorConfig(**raw.get("connector", {})),
            notifier=NotifierConfig(**raw.get("notifier", {})),
            alert=AlertConfig(**raw.get("alert", {})),
        )

    @classmethod
    def default(cls) -> Config:
        return cls()


def _resolve_env_vars(obj: Any) -> Any:
    """Рекурсивно заменяет ${VAR} на значения переменных окружения."""
    if isinstance(obj, str) and obj.startswith("${") and obj.endswith("}"):
        var_name = obj[2:-1]
        return os.environ.get(var_name, obj)
    if isinstance(obj, dict):
        return {k: _resolve_env_vars(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve_env_vars(item) for item in obj]
    return obj
