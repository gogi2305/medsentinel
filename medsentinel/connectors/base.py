"""Базовый интерфейс коннектора к МИС."""

from __future__ import annotations

from abc import ABC, abstractmethod

from medsentinel.core.context import PatientContext


class BaseConnector(ABC):
    """
    Базовый класс для коннекторов к медицинским информационным системам.

    Каждая МИС (ЕМИАС, ЕГИСЗ, OpenMRS, и т.д.) реализует свой коннектор,
    который наследуется от этого класса.
    """

    @abstractmethod
    async def get_patient_context(self, patient_id: str) -> PatientContext:
        """
        Получить полный контекст пациента из МИС.

        Подтягивает историю болезни, хронические диагнозы,
        текущие назначения, аллергии, результаты анализов.
        """
        ...

    @abstractmethod
    async def get_current_visit_data(self, patient_id: str, visit_id: str) -> dict:
        """
        Получить данные текущего визита/обращения.

        Жалобы, осмотр, витальные показатели, назначения.
        """
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Проверить доступность МИС."""
        ...
