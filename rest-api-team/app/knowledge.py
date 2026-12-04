"""Доступ до бази знань із ЛР 2 як інструмента агента-дослідника."""

import os
from collections.abc import Callable
from pathlib import Path

NOT_FOUND = "NOT_FOUND: knowledge base is not configured (set KB_AGENT_DIR)"


def load_search() -> Callable[..., str]:
    """Повертає search_knowledge з проєкту ЛР 2 або заглушку.

    Імпорт лінивий: без налаштованої бази система працює далі, а в тестах
    інструмент підміняється сценарієм.
    """
    root = os.getenv("KB_AGENT_DIR")
    if not root or not (Path(root) / "kb" / "tools.py").exists():
        return lambda query, tag=None: NOT_FOUND
    import sys

    from dotenv import load_dotenv

    # База ЛР 2 читає власний .env: сховище, колекція, пороги
    load_dotenv(Path(root) / ".env", override=False)
    sys.path.insert(0, str(Path(root).resolve()))
    try:
        from kb import tools as kb_tools
    except ImportError:
        return lambda query, tag=None: NOT_FOUND
    finally:
        sys.path.pop(0)
    try:
        engine = kb_tools.build_tools()
    except RuntimeError:
        return lambda query, tag=None: NOT_FOUND

    def search_knowledge(query: str, tag: str | None = None) -> str:
        """Семантичний пошук у сховищі нотаток ЛР 2; цитати у форматі [[Нотатка#Розділ]]."""
        return engine.search_knowledge(query, tag)

    return search_knowledge
