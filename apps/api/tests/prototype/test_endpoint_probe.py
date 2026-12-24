"""回归测试：模型端点不可用时快速失败。

真实故障：模型端点是内网地址，连不上时 agent 子进程会一直挂在请求上，
控制台停在「生成中」像是卡死。现在起子进程之前先探一次 host:port，
不可达就直接推 SSE error 并说明原因。
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.services import ai_config_service  # noqa: E402


@pytest.fixture()
def free_port():
    """拿一个当前没有监听的端口，代表「不可达」。"""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_probe_unreachable_reports_actionable_error(free_port):
    result = ai_config_service.probe_endpoint(f"http://127.0.0.1:{free_port}", timeout=0.5)
    assert result["ok"] is False
    assert str(free_port) in result["error"]
    assert "检查" in result["error"], "错误信息要给出可执行的排查方向"


def test_probe_reachable_returns_ok():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        result = ai_config_service.probe_endpoint(f"http://127.0.0.1:{port}", timeout=1.0)
    assert result["ok"] is True
    assert result["port"] == port


def test_probe_normalizes_missing_scheme(free_port):
    """baseUrl 常见写法不带协议，也要能解析。"""
    result = ai_config_service.probe_endpoint(f"127.0.0.1:{free_port}", timeout=0.5)
    assert result["ok"] is False
    assert result.get("port") == free_port


def test_probe_empty_base_url():
    result = ai_config_service.probe_endpoint("")
    assert result["ok"] is False
    assert "没有配置" in result["error"]


def test_default_provider_endpoint_reads_settings(tmp_path, monkeypatch):
    models = tmp_path / "models.json"
    settings = tmp_path / "settings.json"
    models.write_text(
        '{"providers": {"p": {"id": "p", "baseUrl": "http://10.0.0.1:8000"}}}',
        encoding="utf-8",
    )
    settings.write_text('{"defaultProvider": "p"}', encoding="utf-8")
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings)

    assert ai_config_service.default_provider_endpoint() == "http://10.0.0.1:8000"


def test_default_provider_endpoint_single_provider_fallback(tmp_path, monkeypatch):
    """没设默认 provider 时，唯一 provider 可以确定。"""
    models = tmp_path / "models.json"
    settings = tmp_path / "settings.json"
    models.write_text(
        '{"providers": {"only": {"baseUrl": "http://10.0.0.2:8000"}}}', encoding="utf-8"
    )
    settings.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", models)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", settings)

    assert ai_config_service.default_provider_endpoint() == "http://10.0.0.2:8000"
