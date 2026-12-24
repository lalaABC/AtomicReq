"""决策模型独立配置、密钥隔离、自动协议推断与接口路由测试。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from app.services import ai_config_service, ai_decision_config, ai_decision_probe
from app.services.ai_config_validation import ConfigError


@pytest.fixture()
def isolated_ai_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    models = tmp_path / "models.json"
    settings = tmp_path / "settings.json"
    env = tmp_path / ".env"
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings)
    monkeypatch.setattr(ai_config_service, "ENV_PATH", env)
    monkeypatch.setattr(ai_config_service.paths, "API_ROOT", tmp_path)
    return tmp_path


def _base_payload() -> dict[str, Any]:
    return {
        "providers": [
            {
                "id": "magpie",
                "name": "magpie",
                "baseUrl": "http://127.0.0.1:3425/v1",
                "api": "openai-completions",
                "apiKey": "magpie-key",
                "models": [{"id": "auto/glm-5.3-flash", "name": "GLM"}],
            },
            {
                "id": "google",
                "name": "Google AI Studio",
                "baseUrl": "https://generativelanguage.googleapis.com/v1beta/openai",
                "api": "openai-completions",
                "apiKey": "goog-key",
                "models": [{"id": "gemini-decision-2", "name": "Gemini Decision 2"}],
            },
        ],
        "defaults": {
            "provider": "magpie",
            "model": "auto/glm-5.3-flash",
            "thinkingLevel": "medium",
        },
    }


def test_decision_endpoint_url_normalization() -> None:
    assert (
        ai_decision_probe.decision_endpoint_url(
            "google-decisions", "https://generativelanguage.googleapis.com"
        )
        == "https://generativelanguage.googleapis.com/v1beta/decisions"
    )
    assert (
        ai_decision_probe.decision_endpoint_url(
            "google-decisions", "https://generativelanguage.googleapis.com/v1beta/openai"
        )
        == "https://generativelanguage.googleapis.com/v1beta/decisions"
    )
    assert (
        ai_decision_probe.decision_endpoint_url("startlux-systemone", "http://192.168.168.235:8093")
        == "http://192.168.168.235:8093/v1/systemone"
    )
    assert (
        ai_decision_probe.decision_endpoint_url("openai-decisions", "http://127.0.0.1:3425/v1")
        == "http://127.0.0.1:3425/v1/decisions"
    )
    assert ai_decision_probe.infer_protocol_candidates(
        "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-decision-2"
    ) == ["google-decisions"]
    assert ai_decision_probe.infer_protocol_candidates(
        "https://api.openai.com/v1", "gpt-6-luna"
    ) == ["openai-decisions"]
    magpie_candidates = ai_decision_probe.infer_protocol_candidates(
        "http://127.0.0.1:3425/v1", "google/models/gemini-decision-2"
    )
    assert magpie_candidates[0] == "startlux-systemone"
    assert "openai-decisions" in magpie_candidates


def test_save_standalone_decision_model_preserves_and_isolates_key(isolated_ai_dir: Path) -> None:
    payload = _base_payload()
    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "",
        "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
        "model": "gemini-decision-2",
        "apiKey": "decision-secret-123",
    }
    saved = ai_config_service.save_config(payload)["data"]

    dm = saved["decisionModel"]
    assert dm["enabled"] is True
    assert "protocol" not in dm
    assert dm["model"] == "gemini-decision-2"
    assert dm["apiKey"]["configured"] is True
    assert dm["effectiveApiKeyConfigured"] is True

    # models.json 不应混入决策模型独立配置，避免干扰 Pi 对话运行时
    models_text = (isolated_ai_dir / "models.json").read_text(encoding="utf-8")
    assert "gemini-decision-2" in models_text  # 来自 _base_payload 中的 google 供应商
    assert "decisionModel" not in models_text

    env_text = (isolated_ai_dir / ".env").read_text(encoding="utf-8")
    assert "AI_DECISION_MODEL_API_KEY=decision-secret-123" in env_text
    assert "AI_API_KEY_MAGPIE=magpie-key" in env_text

    # 后续只保存默认模型或供应商（不传 decisionModel）时，决策模型配置与密钥不能丢
    ai_config_service.save_config(_base_payload())
    reloaded = ai_config_service.load_config()
    assert reloaded["decisionModel"]["enabled"] is True
    assert reloaded["decisionModel"]["apiKey"]["configured"] is True
    assert "AI_DECISION_MODEL_API_KEY=decision-secret-123" in (isolated_ai_dir / ".env").read_text(
        encoding="utf-8"
    )

    # 清除决策模型密钥不影响供应商密钥
    cleared = ai_decision_config.clear_decision_key()["data"]
    assert cleared["decisionModel"]["apiKey"]["configured"] is False
    assert ai_config_service._resolve_key("magpie") == "magpie-key"


def test_validation_rejects_incomplete_enabled_decision_model(isolated_ai_dir: Path) -> None:
    payload = _base_payload()
    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "",
        "baseUrl": "",
        "model": "gemini-decision-2",
    }
    with pytest.raises(ConfigError, match="Base URL"):
        ai_config_service.save_config(payload)

    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "",
        "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
        "model": "",
    }
    with pytest.raises(ConfigError, match="模型 ID"):
        ai_config_service.save_config(payload)

    # 非 googleapis 端点（如本地 StartLux System One）允许不写 model
    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "",
        "baseUrl": "http://192.168.168.235:8093",
        "model": "",
    }
    res = ai_config_service.save_config(payload)["data"]
    assert res["decisionModel"]["enabled"] is True


def test_provider_linked_decision_model_and_probe(
    isolated_ai_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _base_payload()
    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "google",
        "baseUrl": "",
        "model": "gemini-decision-2",
    }
    saved = ai_config_service.save_config(payload)["data"]
    assert saved["decisionModel"]["effectiveBaseUrl"] == (
        "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    assert saved["decisionModel"]["effectiveApiKeyConfigured"] is True

    captured: dict[str, Any] = {}

    class _FakeResponse:
        status_code = 200
        text = "{}"

        def json(self) -> dict[str, Any]:
            return {"answers": {"is_requirement": {"noul": 0.94, "confidence": 0.94}}}

    class _FakeClient:
        def __init__(self, *, timeout: float) -> None:
            captured["timeout"] = timeout

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def post(self, url: str, *, headers: dict[str, str], json: dict[str, Any]) -> _FakeResponse:
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    result = ai_decision_config.run_decision_test()
    assert result["ok"] is True
    assert result["protocol"] == "google-decisions"
    assert result["endpoint"] == "https://generativelanguage.googleapis.com/v1beta/decisions"
    assert result["sampleProbability"] == 0.94
    assert captured["headers"]["x-goog-api-key"] == "goog-key"
    assert captured["json"]["model"] == "gemini-decision-2"


def test_magpie_systemone_auto_route_and_404_fallback(
    isolated_ai_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _base_payload()
    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "magpie",
        "baseUrl": "",
        "model": "google/models/gemini-decision-2",
    }
    ai_config_service.save_config(payload)

    calls: list[str] = []

    class _FakeResponse:
        def __init__(self, status_code: int, data: dict[str, Any]) -> None:
            self.status_code = status_code
            self._data = data
            self.text = json.dumps(data)

        def json(self) -> dict[str, Any]:
            return self._data

    class _FakeClient:
        def __init__(self, *, timeout: float) -> None:
            pass

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def post(self, url: str, *, headers: dict[str, str], json: dict[str, Any]) -> _FakeResponse:
            calls.append(url)
            if url == "http://127.0.0.1:3425/v1/systemone":
                return _FakeResponse(200, {"answers": {"is_requirement": {"noul": 0.97}}})
            if url.endswith("/systemone"):
                return _FakeResponse(404, {"error": "not found"})
            return _FakeResponse(200, {"answers": {"is_requirement": {"noul": 0.89}}})

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    magpie_res = ai_decision_config.run_decision_test()
    assert magpie_res["ok"] is True
    assert magpie_res["protocol"] == "startlux-systemone"
    assert magpie_res["endpoint"] == "http://127.0.0.1:3425/v1/systemone"
    assert calls == ["http://127.0.0.1:3425/v1/systemone"]

    calls.clear()
    fallback_res = ai_decision_config.run_decision_test(
        {
            "enabled": True,
            "providerId": "",
            "baseUrl": "http://10.0.0.88:8000/v1",
            "model": "gpt-decision",
        }
    )
    assert fallback_res["ok"] is True
    assert fallback_res["protocol"] == "openai-decisions"
    assert calls == [
        "http://10.0.0.88:8000/v1/systemone",
        "http://10.0.0.88:8000/v1/decisions",
    ]


def test_test_decision_does_not_leak_saved_key_to_different_url(
    isolated_ai_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _base_payload()
    payload["decisionModel"] = {
        "enabled": True,
        "providerId": "",
        "baseUrl": "http://192.168.168.235:8093",
        "model": "",
        "apiKey": "lan-secret",
    }
    ai_config_service.save_config(payload)

    captured: dict[str, Any] = {}

    class _FakeResponse:
        status_code = 200
        text = "{}"

        def json(self) -> dict[str, Any]:
            return {"answers": {"is_requirement": {"noul": 0.88}}}

    class _FakeClient:
        def __init__(self, *, timeout: float) -> None:
            pass

        def __enter__(self) -> _FakeClient:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def post(self, url: str, *, headers: dict[str, str], json: dict[str, Any]) -> _FakeResponse:
            captured["headers"] = headers
            return _FakeResponse()

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    ai_decision_config.run_decision_test(
        {
            "enabled": True,
            "providerId": "",
            "baseUrl": "http://10.0.0.99:8093",
            "model": "",
        }
    )
    assert "Authorization" not in captured["headers"]


def test_ai_config_decision_routes(
    client, bd_client, isolated_ai_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 写入临时配置并验证 GET/POST/DELETE/TEST 路由
    save_resp = client.post(
        "/api/v1/ai/config",
        json={
            **_base_payload(),
            "decisionModel": {
                "enabled": True,
                "providerId": "",
                "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
                "model": "gemini-decision-2",
                "apiKey": "route-secret",
            },
        },
    )
    assert save_resp.status_code == 200, save_resp.text
    assert save_resp.json()["decisionModel"]["apiKey"]["configured"] is True

    get_resp = client.get("/api/v1/ai/config")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["decisionModel"]["model"] == "gemini-decision-2"
    assert "route-secret" not in json.dumps(body)
    assert "decisionProtocols" not in (body.get("options") or {})

    monkeypatch.setattr(
        ai_decision_probe,
        "invoke_decision",
        lambda *_a, **_kw: ({"answers": {"is_requirement": {"noul": 0.91}}}, 125),
    )
    test_resp = client.post("/api/v1/ai/decision/test", json={})
    assert test_resp.status_code == 200, test_resp.text
    assert test_resp.json()["ok"] is True
    assert test_resp.json()["protocol"] == "google-decisions"
    assert test_resp.json()["latencyMs"] == 125
    assert test_resp.json()["sampleProbability"] == 0.91

    del_resp = client.delete("/api/v1/ai/config/decision-api-key")
    assert del_resp.status_code == 200
    assert del_resp.json()["decisionModel"]["apiKey"]["configured"] is False

    # 非管理员无权修改或测试
    assert bd_client.post("/api/v1/ai/decision/test", json={}).status_code == 403
    assert bd_client.delete("/api/v1/ai/config/decision-api-key").status_code == 403
