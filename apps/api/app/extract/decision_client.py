from __future__ import annotations

import time
from typing import Any

import httpx


class DecisionAPIError(RuntimeError):
    pass


class DecisionClient:
    """Thin client for the LAN StartLux decision API. Never writes to the database."""

    def __init__(
        self,
        base_url: str = "http://192.168.168.235:8093",
        *,
        timeout: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

    def health(self) -> dict[str, Any]:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(f"{self.base_url}/health")
            response.raise_for_status()
            return response.json()

    def models(self) -> dict[str, Any]:
        with httpx.Client(timeout=10.0) as client:
            response = client.get(f"{self.base_url}/v1/models")
            response.raise_for_status()
            return response.json()

    def decide(
        self,
        state: str | dict[str, Any],
        questions: dict[str, dict[str, Any]],
        *,
        think_mode: str = "never",
        gate: float | None = None,
        think_budget: int | None = None,
        return_details: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "state": state,
            "questions": questions,
            "think_mode": think_mode,
            "return_details": return_details,
        }
        if gate is not None:
            payload["gate"] = gate
        if think_budget is not None:
            payload["think_budget"] = think_budget

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(f"{self.base_url}/v1/systemone", json=payload)
                if response.status_code in {429, 502, 503, 504} and attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                if response.status_code >= 400:
                    raise DecisionAPIError(
                        f"decision API HTTP {response.status_code}: {response.text[:300]}"
                    )
                return response.json()
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise DecisionAPIError(f"decision API request failed: {exc}") from exc
        raise DecisionAPIError(f"decision API request failed: {last_error}")
