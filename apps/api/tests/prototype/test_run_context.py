"""桥接层落盘目录只由服务端注入推导：模型传不了路径，注入缺失直接报错。"""

from __future__ import annotations

import pytest
from app.prototype import agent_bridge, paths
from app.prototype.core import project_config

PAGE = '<main data-region="main">内容</main>'
INJECTED = ("PROTOTYPE_TENANT_ID", "PROTOTYPE_PROJECT_ID", "PROTOTYPE_ID")


def _write_page(**extra: object) -> dict:
    return {
        "action": "write_page",
        "planApproved": True,
        "id": "A01",
        "title": "首页",
        "module": "运营",
        "html": PAGE,
        **extra,
    }


@pytest.mark.parametrize("missing", INJECTED)
def test_missing_injection_is_rejected(missing, monkeypatch):
    for name in INJECTED:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(missing, "")  # 注入缺失或为空都算缺失
    result = agent_bridge.dispatch(_write_page())
    assert result["ok"] is False
    assert missing in result["error"] and "注入" in result["error"]
    assert list(paths.DATA_ROOT.rglob("*")) == [], "注入缺失时不得落盘任何文件"


def test_model_supplied_output_is_ignored(run_context):
    result = agent_bridge.dispatch(
        _write_page(output="../../escape", zip="/tmp/evil.zip", id="../../../evil")
    )
    assert result["ok"] is False and "页面路径越界" in result["error"]

    result = agent_bridge.dispatch(_write_page(output="../../escape", zip="/tmp/evil.zip"))
    assert result["ok"], result
    assert result["data"]["file"] == "pages/admin/a01.html"
    assert result["data"]["viewer"] == "/prototype-viewer/p"
    assert (run_context / "pages" / "admin" / "a01.html").is_file()
    written = {item for item in paths.DATA_ROOT.rglob("*") if item.is_file()}
    assert written == {run_context / "config.js", run_context / "pages" / "admin" / "a01.html"}


def test_staging_dir_used_when_run_id_injected(run_context, monkeypatch):
    monkeypatch.setenv("PROTOTYPE_RUN_ID", "prun_1")
    assert agent_bridge.dispatch(_write_page())["ok"]
    assert (run_context / ".staging" / "prun_1" / "pages" / "admin" / "a01.html").is_file()
    assert not (run_context / "pages").exists(), "生成期不得直接写正式目录"


def test_list_projects_only_lists_this_project(run_context):
    other = paths.prototype_dir("u", "proj_other", "p_other")
    for target, name in (
        (run_context, "本项目原型"),
        (paths.prototype_dir("u", "proj", "p2"), "同项目另一个"),
        (other, "别的项目"),
    ):
        project_config.write_config_js(target, name, "v1.0", [])
    result = agent_bridge.dispatch({"action": "list_projects"})
    assert result["ok"], result
    assert {item["id"] for item in result["data"]["projects"]} == {"p", "p2"}
    assert all("path" not in item and "output" not in item for item in result["data"]["projects"])


def test_inspect_read_theme_and_package_take_no_path(run_context):
    assert agent_bridge.dispatch(
        {
            "action": "write_theme",
            "projectName": "冷链平台",
            "themeName": "冷链蓝",
            "css": ":root { --brand: #0284C7; }",
            "planApproved": True,
        }
    )["ok"]
    assert agent_bridge.dispatch(_write_page())["ok"]

    inspected = agent_bridge.dispatch({"action": "inspect_project", "output": "../../escape"})
    assert inspected["ok"], inspected
    assert inspected["data"]["prototypeId"] == "p"
    assert inspected["data"]["hasThemeCss"] is True

    theme = agent_bridge.dispatch({"action": "read_theme"})
    assert theme["ok"] and "--brand: #0284C7" in theme["data"]["css"]

    packaged = agent_bridge.dispatch({"action": "package", "zip": "/tmp/evil.zip"})
    assert packaged["ok"], packaged
    assert packaged["data"]["zipDir"] == "dist"
    assert list((run_context / "dist").glob("*.zip")), "离线包只落在原型目录的 dist/ 下"
