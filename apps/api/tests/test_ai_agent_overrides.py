"""测试按智能体独立 AI 配置校验/解析，以及原型流式双层超时（空闲早停与心跳保活）。"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import pytest
from app.services import ai_agent_profiles, prototype_run_service, prototype_run_stream
from app.services.ai_config_validation import ConfigError, validate

SAMPLE_PROVIDERS = [
    {
        "id": "magpie",
        "name": "magpie",
        "baseUrl": "http://127.0.0.1:3425/v1",
        "api": "openai-completions",
        "models": [
            {"id": "auto/deepseek-v4.1-flash", "name": "4.1 Flash"},
            {"id": "auto/deepseek-v4-pro", "name": "V4 Pro"},
        ],
    }
]


def test_validate_and_resolve_agent_overrides() -> None:
    cleaned = validate(
        {
            "providers": SAMPLE_PROVIDERS,
            "defaults": {
                "provider": "magpie",
                "model": "auto/deepseek-v4-pro",
                "thinkingLevel": "medium",
            },
            "agentOverrides": {
                "prototype-agent": {
                    "provider": "magpie",
                    "model": "auto/deepseek-v4.1-flash",
                    "thinkingLevel": "low",
                },
                "estimate-agent": {
                    "thinkingLevel": "off",
                },
                "growth-agent": {},
            },
        }
    )
    overrides = cleaned["agentOverrides"]
    assert overrides == {
        "prototype-agent": {
            "provider": "magpie",
            "model": "auto/deepseek-v4.1-flash",
            "thinkingLevel": "low",
        },
        "estimate-agent": {"thinkingLevel": "off"},
    }

    settings_doc = {
        "defaultProvider": "magpie",
        "defaultModel": "auto/deepseek-v4-pro",
        "defaultThinkingLevel": "medium",
        "agentOverrides": overrides,
    }
    assert (
        ai_agent_profiles.resolve_agent_model_ref(settings_doc, "prototype-agent")
        == "magpie/auto/deepseek-v4.1-flash"
    )
    assert (
        ai_agent_profiles.resolve_agent_model_ref(settings_doc, "requirement-document-agent")
        == "magpie/auto/deepseek-v4-pro"
    )
    assert ai_agent_profiles.resolve_agent_thinking(settings_doc, "estimate-agent") == "off"
    assert ai_agent_profiles.resolve_agent_thinking(settings_doc, "growth-agent") == "medium"

    view = ai_agent_profiles.build_agent_configs_view(settings_doc)
    assert len(view) == 9
    proto_item = next(item for item in view if item["id"] == "prototype-agent")
    assert proto_item["effectiveModel"] == "auto/deepseek-v4.1-flash"
    assert proto_item["effectiveThinkingLevel"] == "low"
    assert proto_item["modelSource"] == "self"
    assert proto_item["thinkingSource"] == "self"
    assert proto_item["recommendedThinkingLevel"] == "medium"

    mobile_item = next(item for item in view if item["id"] == "prototype-mobile-agent")
    assert mobile_item["parentId"] == "prototype-agent"
    assert mobile_item["parentName"] == "原型规划智能体"
    assert mobile_item["modelSource"] == "parent"
    assert mobile_item["thinkingSource"] == "parent"
    assert mobile_item["recommendedThinkingLevel"] == "low"

    req_item = next(item for item in view if item["id"] == "requirement-agent")
    assert req_item["parentId"] == ""
    assert req_item["thinkingSource"] == "default"
    # 子智能体未单独配置时继承 prototype-agent 的覆写设置
    assert (
        ai_agent_profiles.resolve_agent_model_ref(settings_doc, "prototype-mobile-agent")
        == "magpie/auto/deepseek-v4.1-flash"
    )
    assert ai_agent_profiles.resolve_agent_thinking(settings_doc, "prototype-admin-agent") == "low"


def test_validate_agent_overrides_rejects_invalid_entries() -> None:
    base = {
        "providers": SAMPLE_PROVIDERS,
        "defaults": {
            "provider": "magpie",
            "model": "auto/deepseek-v4-pro",
            "thinkingLevel": "medium",
        },
    }
    with pytest.raises(ConfigError, match="未知的智能体标识"):
        validate({**base, "agentOverrides": {"unknown-agent": {"thinkingLevel": "low"}}})

    with pytest.raises(ConfigError, match="必须同时选择供应商和模型"):
        validate({**base, "agentOverrides": {"prototype-agent": {"provider": "magpie"}}})

    with pytest.raises(ConfigError, match="不在对应供应商的模型清单里"):
        validate(
            {
                **base,
                "agentOverrides": {"prototype-agent": {"provider": "magpie", "model": "not-exist"}},
            }
        )


def test_generation_timeout_seconds_covers_stage_one_and_waves() -> None:
    assert prototype_run_service.generation_timeout_seconds(1) == 300
    assert prototype_run_service.generation_timeout_seconds(3) == 300
    # 默认 5 并发，7 页分 2 波：max(300, 150 + 2*120) = 390
    assert prototype_run_service.generation_timeout_seconds(7) == 390


class _FakeStdout:
    def __init__(self, script: list[tuple[float, bytes]]) -> None:
        self._script = list(script)

    async def readline(self) -> bytes:
        if not self._script:
            await asyncio.sleep(5)
            return b""
        delay, payload = self._script.pop(0)
        if delay > 0:
            await asyncio.sleep(delay)
        return payload


class _FakeProc:
    def __init__(self, script: list[tuple[float, bytes]]) -> None:
        self.stdout = _FakeStdout(script)
        self.killed = False

    def kill(self) -> None:
        self.killed = True

    async def wait(self) -> int:
        return 124 if self.killed else 0


def test_pump_agent_output_triggers_idle_timeout_early() -> None:
    async def run() -> tuple[list[tuple[str, object]], list[str], _FakeProc]:
        proc = _FakeProc([])
        run_obj = SimpleNamespace(mode="generate")
        trace = prototype_run_stream.new_trace()
        logs: list[str] = []
        events: list[tuple[str, object]] = []
        async for kind, val in prototype_run_stream.pump_agent_output(
            proc,  # type: ignore[arg-type]
            run_obj,  # type: ignore[arg-type]
            trace,
            logs,
            started=time.monotonic(),
            timeout_seconds=10,
            idle_timeout_seconds=0.15,
        ):
            events.append((kind, val))
        return events, logs, proc

    events, logs, proc = asyncio.run(run())
    assert proc.killed is True
    assert events[-1] == ("exit", 124)
    assert any("无输出响应" in line for line in logs)


def test_pump_agent_output_heartbeat_keeps_alive() -> None:
    async def run() -> tuple[list[tuple[str, object]], list[str], _FakeProc]:
        proc = _FakeProc(
            [
                (0.08, b'@@HEARTBEAT@@{"stage":"theme","chars":500}\n'),
                (0.08, b'@@HEARTBEAT@@{"stage":"M01","chars":1200}\n'),
                (0.02, b""),
            ]
        )
        run_obj = SimpleNamespace(mode="generate")
        trace = prototype_run_stream.new_trace()
        logs: list[str] = []
        events: list[tuple[str, object]] = []
        async for kind, val in prototype_run_stream.pump_agent_output(
            proc,  # type: ignore[arg-type]
            run_obj,  # type: ignore[arg-type]
            trace,
            logs,
            started=time.monotonic(),
            timeout_seconds=10,
            idle_timeout_seconds=0.14,
        ):
            events.append((kind, val))
        return events, logs, proc

    events, logs, proc = asyncio.run(run())
    assert proc.killed is False
    assert events[-1] == ("exit", 0)
    assert any("heartbeat" in str(val) for kind, val in events if kind == "chunk")
    assert logs == []


def _setup_isolated_ai_env(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from app.services import ai_config_mcp, ai_config_service

    models_path = tmp_path / "models.json"
    settings_path = tmp_path / "settings.json"
    mcp_path = tmp_path / "mcp.json"
    env_path = tmp_path / ".env"
    models_path.write_text(
        json.dumps({"providers": {p["id"]: p for p in SAMPLE_PROVIDERS}}),
        encoding="utf-8",
    )
    mcp_path.write_text(
        json.dumps({"mcpServers": {"context7": {"command": "npx", "enabled": True}}}),
        encoding="utf-8",
    )
    settings_path.write_text(
        json.dumps(
            {
                "defaultProvider": "magpie",
                "defaultModel": "auto/deepseek-v4-pro",
                "defaultThinkingLevel": "medium",
                "agentOverrides": {
                    "estimate-agent": {"thinkingLevel": "off"},
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models_path)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings_path)
    monkeypatch.setattr(ai_config_mcp, "MCP_PATH", mcp_path)
    monkeypatch.setattr(ai_config_service, "ENV_PATH", env_path)


def test_pipeline_view_metadata_and_single_agent_override_endpoint(
    client, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_isolated_ai_env(tmp_path, monkeypatch)

    # 流水线元数据校验
    cfg = client.get("/api/v1/ai/config")
    assert cfg.status_code == 200, cfg.text
    agents = cfg.json()["agentConfigs"]
    assert [a["pipelineOrder"] for a in agents] == list(range(1, 10))
    mobile = next(a for a in agents if a["id"] == "prototype-mobile-agent")
    assert mobile["pipelineStage"] == "原型阶段"
    assert mobile["promptId"] == "prototype-mobile"
    assert "visualSkillIds" not in mobile
    assert {t["name"] for t in mobile["tools"]} == {
        "read",
        "write_page",
        "read_page",
        "revise_page",
        "revise_region",
    }
    assert mobile["mcpBindings"] == {"context7": True}
    req = next(a for a in agents if a["id"] == "requirement-agent")
    assert "search_standard_assets" in {t["name"] for t in req["tools"]}
    assert req["mcpBindings"] == {"context7": False}
    growth = next(a for a in agents if a["id"] == "growth-agent")
    assert growth["extraPromptIds"] == ["asset-copilot"]
    assert "submit_asset_advice" in {t["name"] for t in growth["tools"]}
    closure = next(a for a in agents if a["id"] == "closure-review-agent")
    assert "submit_closure_review" in closure["promptAnchors"]
    assert [t["name"] for t in closure["tools"]] == ["submit_closure_review"]

    # 单点保存：修改 prototype-mobile-agent，不得冲掉 estimate-agent 现有覆写
    updated = client.put(
        "/api/v1/ai/agents/prototype-mobile-agent",
        json={
            "provider": "magpie",
            "model": "auto/deepseek-v4.1-flash",
            "thinkingLevel": "low",
        },
    )
    assert updated.status_code == 200, updated.text
    after_agents = updated.json()["agentConfigs"]
    mob_after = next(a for a in after_agents if a["id"] == "prototype-mobile-agent")
    est_after = next(a for a in after_agents if a["id"] == "estimate-agent")
    assert mob_after["effectiveModel"] == "auto/deepseek-v4.1-flash"
    assert mob_after["effectiveThinkingLevel"] == "low"
    assert mob_after["modelSource"] == "self"
    assert est_after["effectiveThinkingLevel"] == "off"

    # 清空为继承默认
    cleared = client.put(
        "/api/v1/ai/agents/prototype-mobile-agent",
        json={"provider": "", "model": "", "thinkingLevel": ""},
    )
    assert cleared.status_code == 200, cleared.text
    mob_cleared = next(
        a for a in cleared.json()["agentConfigs"] if a["id"] == "prototype-mobile-agent"
    )
    assert mob_cleared["modelSource"] == "default"

    # 未知智能体或无效模型被拒
    bad_agent = client.put("/api/v1/ai/agents/not-a-real-agent", json={"thinkingLevel": "low"})
    assert bad_agent.status_code == 400
    bad_model = client.put(
        "/api/v1/ai/agents/prototype-mobile-agent",
        json={"provider": "magpie", "model": "not-exist"},
    )
    assert bad_model.status_code == 400


def test_agent_tool_overrides_and_mcp_bindings_endpoint(
    client, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_isolated_ai_env(tmp_path, monkeypatch)

    # 工具启停与 MCP 绑定单点修改：可选工具与 MCP 可开关，核心必选工具不可关闭
    toggled = client.put(
        "/api/v1/ai/agents/requirement-agent",
        json={
            "toolOverrides": {"read_project_memories": False},
            "mcpBindings": {"context7": True},
        },
    )
    assert toggled.status_code == 200, toggled.text
    req_toggled = next(a for a in toggled.json()["agentConfigs"] if a["id"] == "requirement-agent")
    mem_tool = next(t for t in req_toggled["tools"] if t["name"] == "read_project_memories")
    assert mem_tool["enabled"] is False
    assert mem_tool["required"] is False
    assert req_toggled["mcpBindings"] == {"context7": True}

    bad_required_tool = client.put(
        "/api/v1/ai/agents/requirement-agent",
        json={"toolOverrides": {"submit_requirement_analysis": False}},
    )
    assert bad_required_tool.status_code == 400
    bad_mcp = client.put(
        "/api/v1/ai/agents/requirement-agent",
        json={"mcpBindings": {"no-such-mcp": True}},
    )
    assert bad_mcp.status_code == 400
