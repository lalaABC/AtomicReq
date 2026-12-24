"""回归测试：全局 AI 配置按 provider 隔离密钥。

多供应商时最危险的 bug 是「所有 provider 共用一个 AI_API_KEY」：切换供应商
会串 key。这里守住：每个 provider 独立变量、清除只影响目标、ID 映射冲突要拒绝。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.services import ai_config_service  # noqa: E402


@pytest.fixture()
def config_dir(tmp_path, monkeypatch):
    models = tmp_path / "models.json"
    settings = tmp_path / "settings.json"
    env = tmp_path / ".env"
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings)
    monkeypatch.setattr(ai_config_service, "ENV_PATH", env)
    monkeypatch.setattr(ai_config_service.paths, "API_ROOT", tmp_path)
    return tmp_path


def _payload() -> dict:
    return {
        "providers": [
            {
                "id": "alpha",
                "name": "Alpha",
                "baseUrl": "http://alpha.local/v1",
                "api": "openai-completions",
                "apiKey": "key-a",
                "models": [{"id": "m1", "name": "M1", "contextWindow": 1000, "maxTokens": 100}],
            },
            {
                "id": "beta",
                "name": "Beta",
                "baseUrl": "http://beta.local/v1",
                "api": "openai-completions",
                "apiKey": "key-b",
                "models": [{"id": "m2", "name": "M2", "contextWindow": 1000, "maxTokens": 100}],
            },
        ],
        "defaults": {"provider": "alpha", "model": "m1", "thinkingLevel": "medium"},
    }


def test_each_provider_gets_its_own_key(config_dir):
    ai_config_service.save_config(_payload())

    env = config_dir / ".env"
    text = env.read_text(encoding="utf-8")
    assert "AI_API_KEY_ALPHA=key-a" in text
    assert "AI_API_KEY_BETA=key-b" in text
    assert "AI_API_KEY=" not in text.replace("AI_API_KEY_", "")
    assert (env.stat().st_mode & 0o777) == 0o600

    models = (config_dir / "models.json").read_text(encoding="utf-8")
    assert "$AI_API_KEY_ALPHA" in models
    assert "$AI_API_KEY_BETA" in models

    loaded = ai_config_service.load_config()
    assert "envApiKey" not in loaded
    by_id = {item["id"]: item for item in loaded["providers"]}
    assert by_id["alpha"]["apiKeyVar"] == "AI_API_KEY_ALPHA"
    assert by_id["alpha"]["apiKey"]["configured"] is True
    assert by_id["beta"]["apiKey"]["configured"] is True


def test_resolve_key_is_provider_scoped(config_dir):
    ai_config_service.save_config(_payload())

    assert ai_config_service._resolve_key("alpha") == "key-a"
    assert ai_config_service._resolve_key("beta") == "key-b"
    assert ai_config_service._resolve_key("missing") == ""


def test_clear_key_only_clears_target(config_dir):
    ai_config_service.save_config(_payload())

    ai_config_service.clear_api_key("beta")

    assert ai_config_service._resolve_key("alpha") == "key-a"
    assert ai_config_service._resolve_key("beta") == ""
    by_id = {item["id"]: item for item in ai_config_service.load_config()["providers"]}
    assert by_id["alpha"]["apiKey"]["configured"] is True
    assert by_id["beta"]["apiKey"]["configured"] is False


def test_key_variable_collision_is_rejected(config_dir):
    payload = _payload()
    payload["providers"][0]["id"] = "a-b"
    payload["providers"][1]["id"] = "a_b"
    with pytest.raises(ai_config_service.ConfigError, match="密钥变量名冲突"):
        ai_config_service.save_config(payload)
