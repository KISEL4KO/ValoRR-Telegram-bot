import html
import re

import requests

BASE_URL = "https://valorant-api.com/v1"


def fetch_agents(lang: str = "ru-RU") -> list[dict]:
    """Возвращает список играбельных агентов."""
    resp = requests.get(
        f"{BASE_URL}/agents",
        params={"isPlayableCharacter": "true", "language": lang},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["data"]


def fetch_version() -> str:
    """Возвращает текущую версию игры, например '11.08'."""
    resp = requests.get(f"{BASE_URL}/version", timeout=10)
    resp.raise_for_status()
    return resp.json()["data"]["version"]


def clean_text(text: str | None) -> str | None:
    """Адаптирует игровой текст под HTML-режим Telegram."""
    if text is None:
        return None
    text = html.escape(text, quote=False)
    text = re.sub(r"&lt;\w+&gt;(.*?)&lt;/&gt;", r"<b>\1</b>", text, flags=re.DOTALL)
    text = text.replace("\xa0", " ").replace("\r\n", "\n")
    return text.strip()


if __name__ == "__main__":
    import json

    agents = fetch_agents()
    print("Версия игры:", fetch_version())
    print("Агентов:", len(agents))
    print(json.dumps(agents[0], ensure_ascii=False, indent=2))