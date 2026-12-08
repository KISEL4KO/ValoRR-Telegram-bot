from typing import Any

import requests


class ValorantApiClient:
    """HTTP-адаптер для публичного REST API valorant-api.com."""

    def __init__(self, base_url: str = "https://valorant-api.com/v1", timeout: int = 10) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def fetch_agents(self, lang: str = "ru-RU") -> list[dict[str, Any]]:
        resp = requests.get(
            f"{self._base_url}/agents",
            params={"isPlayableCharacter": "true", "language": lang},
            timeout=self._timeout,
        )
        resp.raise_for_status()
        return resp.json()["data"]

    def fetch_version(self) -> str:
        resp = requests.get(f"{self._base_url}/version", timeout=self._timeout)
        resp.raise_for_status()
        return resp.json()["data"]["version"]