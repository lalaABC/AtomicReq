"""AI 供应商模型 ID 放开校验、质检余额不足透传与工具调用描述测试。"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.services import (
    ai_config_service,
    ai_config_validation,
    ai_connectivity_service,
    ai_requirement_chat_run,
    ai_requirement_reply,
    closure_review_model,
)


@pytest.mark.parametrize(
    "model_id",
    [
        "claude-sonnet-4@20250514",
        "[次]gpt-5-turbo",
        "Qwen/Qwen2.5-72B-Instruct:free",
        "model+thinking (v2)",
        "ep-20261211-abc_123",
    ],
)
def test_model_id_allows_arbitrary_provider_formats(model_id: str) -> None:
    cleaned = ai_config_validation._check_model_id(model_id, "模型 ID")
    assert cleaned == model_id


def test_model_id_rejects_control_chars_and_provider_rejects_slash() -> None:
    with pytest.raises(ai_config_validation.ConfigError):
        ai_config_validation._check_model_id("bad\nmodel", "模型 ID")
    with pytest.raises(ai_config_validation.ConfigError):
        ai_config_validation._check_provider_id("bad/provider", "provider ID")


def test_closure_review_preserves_insufficient_balance_and_auth_messages() -> None:
    assert "余额不足" in closure_review_model._safe_model_message(
        "deepseek API error (402): Insufficient Balance"
    )
    assert "凭据无效" in closure_review_model._safe_model_message(
        "401 unauthorized invalid api key"
    )
    assert "限流" in closure_review_model._safe_model_message("429 rate limit exceeded")


def test_requirement_tool_call_description_and_error_classification() -> None:
    label, target = ai_requirement_reply.describe_tool_call(
        "search_standard_assets", {"query": "订单退款"}
    )
    assert label == "检索标准资产库"
    assert target == "订单退款"

    assert "余额不足" in ai_requirement_reply.classify_node_model_error(
        "402 insufficient_balance_error"
    )


def test_resolve_model_ref_supports_slash_model_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models_path = tmp_path / "models.json"
    settings_path = tmp_path / "settings.json"
    models_path.write_text(
        json.dumps(
            {
                "providers": {
                    "magpie": {
                        "baseUrl": "http://127.0.0.1:3425/v1",
                        "api": "openai-completions",
                        "models": [{"id": "auto/glm-5.3-flash"}],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    settings_path.write_text(
        json.dumps({"defaultProvider": "magpie", "defaultModel": "auto/glm-5.3-flash"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models_path)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings_path)

    assert ai_config_service.resolve_model_ref("magpie/auto/glm-5.3-flash") == (
        "magpie",
        "auto/glm-5.3-flash",
        "",
    )
    assert ai_config_service.resolve_model_ref("auto/glm-5.3-flash") == (
        "magpie",
        "auto/glm-5.3-flash",
        "",
    )
    assert ai_config_service.model_available("auto/glm-5.3-flash") == (True, "")


def test_stream_record_event_forwards_thinking_progress() -> None:
    ev = ai_requirement_chat_run._record_event(
        {"type": "thinking", "chars": 420},
        proc=SimpleNamespace(),  # type: ignore[arg-type]
        channel=None,
        result_holder=[],
        visible_holder=[],
    )
    assert ev == {"type": "thinking", "chars": "420"}


def test_connectivity_service_returns_probe_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models_path = tmp_path / "models.json"
    settings_path = tmp_path / "settings.json"
    models_path.write_text(
        json.dumps({"providers": {"magpie": {"models": [{"id": "auto/glm-5.3-flash"}]}}}),
        encoding="utf-8",
    )
    settings_path.write_text(
        json.dumps({"defaultProvider": "magpie", "defaultModel": "auto/glm-5.3-flash"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models_path)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings_path)
    monkeypatch.setattr(
        ai_connectivity_service.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "ok": True,
                    "model": "magpie/auto/glm-5.3-flash",
                    "thinkingLevel": "off",
                    "latencyMs": 820,
                    "firstTokenMs": 610,
                    "thinkingChars": 0,
                    "replyPreview": "OK",
                }
            ),
            stderr="",
        ),
    )

    res = ai_connectivity_service.test_model_connection(
        provider_id="magpie", model_id="auto/glm-5.3-flash", thinking_level="off"
    )
    assert res["ok"] is True
    assert res["latencyMs"] == 820
    assert res["thinkingChars"] == 0
