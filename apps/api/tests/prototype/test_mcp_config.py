"""回归测试：MCP 配置读写与校验。

面板要能增删服务器，所以读回形状、校验错误、凭据脱敏都必须有测试——
这些是「保存成功但连接失败」最容易出问题的地方。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.services import ai_config_mcp, ai_config_service  # noqa: E402


@pytest.fixture()
def mcp_file(tmp_path, monkeypatch):
    path = tmp_path / "mcp.json"
    monkeypatch.setattr(ai_config_mcp, "MCP_PATH", path)
    return path


def test_empty_default(mcp_file):
    data = ai_config_mcp.load_mcp()
    assert data["servers"] == []
    assert "codemode" in data["options"]["exposures"]


def test_save_and_reload_stdio(mcp_file):
    result = ai_config_mcp.save_mcp(
        {
            "servers": [
                {
                    "name": "probe",
                    "command": "node",
                    "args": ["server.mjs", "--flag"],
                    "exposure": "direct",
                }
            ]
        }
    )
    assert result["ok"]
    saved = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert saved["mcpServers"]["probe"]["command"] == "node"
    assert saved["mcpServers"]["probe"]["args"] == ["server.mjs", "--flag"]
    assert saved["mcpServers"]["probe"]["exposure"] == "direct"

    reloaded = ai_config_mcp.load_mcp()
    assert reloaded["count"] == 1
    assert reloaded["servers"][0]["transport"] == "stdio"


def test_codemode_is_default_and_not_written(mcp_file):
    """默认 exposure 不落盘，保持与 pi 的默认一致。"""
    ai_config_mcp.save_mcp({"servers": [{"name": "x", "command": "node"}]})
    saved = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert "exposure" not in saved["mcpServers"]["x"]


def test_http_headers_redacted_and_placeholder_not_persisted(mcp_file):
    ai_config_mcp.save_mcp(
        {
            "servers": [
                {
                    "name": "remote",
                    "url": "https://example.com/mcp",
                    "headers": {"Authorization": "Bearer secret", "X-Trace": "1"},
                }
            ]
        }
    )
    listed = ai_config_mcp.load_mcp()["servers"][0]
    assert listed["transport"] == "http"
    assert listed["headers"]["Authorization"] == "***"
    assert listed["headers"]["X-Trace"] == "1"

    # 面板回传脱敏值时不能写回成真凭据
    ai_config_mcp.save_mcp({"servers": [listed]})
    saved = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert "Authorization" not in saved["mcpServers"]["remote"].get("headers", {})
    assert saved["mcpServers"]["remote"]["headers"]["X-Trace"] == "1"


@pytest.mark.parametrize(
    "bad,marker",
    [
        ({"servers": [{"name": "", "command": "x"}]}, "name"),
        ({"servers": [{"name": "bad name", "command": "x"}]}, "不合法"),
        ({"servers": [{"name": "a", "command": "x"}, {"name": "a", "command": "y"}]}, "重复"),
        ({"servers": [{"name": "a"}]}, "command"),
        ({"servers": [{"name": "a", "command": "x", "exposure": "loud"}]}, "exposure"),
        ({"servers": "nope"}, "数组"),
    ],
)
def test_validation_errors(mcp_file, bad, marker):
    with pytest.raises(ai_config_service.ConfigError) as excinfo:
        ai_config_mcp.save_mcp(bad)
    assert marker in str(excinfo.value)


def test_disabled_flag_roundtrip(mcp_file):
    ai_config_mcp.save_mcp({"servers": [{"name": "x", "command": "node", "enabled": False}]})
    saved = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert saved["mcpServers"]["x"]["enabled"] is False
    assert ai_config_mcp.load_mcp()["servers"][0]["enabled"] is False


# ---------------------------------------------------------------- 凭据外发
#
# 「拉取远端列表」曾把已保存的密钥发给表单里填的任意地址，https 不通时还会带着
# 密钥自动降级到明文 http。这里守住两条边界。


def test_provider_matches_saved_address(tmp_path, monkeypatch):
    models = tmp_path / "models.json"
    models.write_text(
        '{"providers": {"p": {"baseUrl": "http://10.0.0.1:8000/v1"}}}', encoding="utf-8"
    )
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models)

    assert ai_config_service.provider_matches("p", "http://10.0.0.1:8000/v1")
    assert ai_config_service.provider_matches("p", "http://10.0.0.1:8000/v1/")
    # 结尾斜杠/大小写归一
    assert ai_config_service.provider_matches("p", "HTTP://10.0.0.1:8000/v1")
    # 不同主机/端口/路径都不算
    assert not ai_config_service.provider_matches("p", "http://10.0.0.2:8000/v1")
    assert not ai_config_service.provider_matches("p", "http://10.0.0.1:9000/v1")
    assert not ai_config_service.provider_matches("p", "http://10.0.0.1:8000/other")


def test_fetch_models_does_not_downgrade_https_with_key(monkeypatch):
    """带凭据时不允许换协议：降级到明文 http 等于把密钥裸发。"""
    calls = []

    def fake_get(url, api_key, timeout):
        calls.append((url, api_key))
        raise ai_config_service.ConfigError("SSL: WRONG_VERSION_NUMBER（模拟协议不对）")

    monkeypatch.setattr(ai_config_service, "_http_get_json", fake_get)
    try:
        ai_config_service.fetch_models("https://example.com", "sk-secret")
    except ai_config_service.ConfigError:
        pass

    schemes = {url.split(":")[0] for url, _key in calls}
    assert schemes == {"https"}, f"带密钥时不应改用 http：{calls}"


def test_fetch_models_may_switch_protocol_without_key(monkeypatch):
    """没有凭据时仍允许换协议，方便排查「服务是 http 却填了 https」。"""
    calls = []

    def fake_get(url, api_key, timeout):
        calls.append(url)
        raise ai_config_service.ConfigError("SSL: WRONG_VERSION_NUMBER")

    monkeypatch.setattr(ai_config_service, "_http_get_json", fake_get)
    try:
        ai_config_service.fetch_models("https://example.com")
    except ai_config_service.ConfigError:
        pass
    assert len(calls) == 2
