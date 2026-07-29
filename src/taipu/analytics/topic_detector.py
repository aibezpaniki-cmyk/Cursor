"""Lightweight topic classification for publications."""

from __future__ import annotations

from dataclasses import dataclass

from taipu.logger import get_logger


@dataclass(frozen=True, slots=True)
class _TopicRule:
    name: str
    keywords: tuple[str, ...]


class TopicDetector:
    """
    Detect a publication topic using keyword heuristics.

    Topics:
    AI, Политика, Экономика, Технологии, Наука, Авто,
    Путешествия, Еда, Здоровье, Другое
    """

    RULES: tuple[_TopicRule, ...] = (
        _TopicRule("AI", ("ai", "нейросет", "chatgpt", "llm", "машинн", "ии", "gpt")),
        _TopicRule(
            "Политика",
            ("политик", "выбор", "президент", "парламент", "санкц", "госуд"),
        ),
        _TopicRule(
            "Экономика",
            ("эконом", "инфляц", "бюджет", "рынок", "акци", "банк", "валют"),
        ),
        _TopicRule(
            "Технологии",
            ("технолог", "смартфон", "софт", "гаджет", "цифров", "стартап", "it"),
        ),
        _TopicRule(
            "Наука",
            ("наук", "исследован", "учен", "эксперимент", "космос", "физик"),
        ),
        _TopicRule("Авто", ("автомоб", "машин", "электрокар", "toyota", "bmw", "дорог")),
        _TopicRule(
            "Путешествия",
            ("путешеств", "туризм", "отпуск", "рейс", "отель", "виза"),
        ),
        _TopicRule("Еда", ("еда", "ресторан", "рецепт", "кухн", "кофе", "блюд")),
        _TopicRule(
            "Здоровье",
            ("здоров", "врач", "медиц", "болезн", "вакцин", "спорт"),
        ),
    )

    def __init__(self) -> None:
        self.logger = get_logger()

    def detect(self, title: str = "", content: str = "", summary: str = "") -> str:
        """Return the best matching topic name."""
        blob = f"{title} {summary} {content}".lower()
        if not blob.strip():
            return "Другое"

        best_name = "Другое"
        best_score = 0
        for rule in self.RULES:
            score = sum(1 for keyword in rule.keywords if keyword in blob)
            if score > best_score:
                best_score = score
                best_name = rule.name

        self.logger.debug("TopicDetector: %s (score=%s)", best_name, best_score)
        return best_name if best_score > 0 else "Другое"
