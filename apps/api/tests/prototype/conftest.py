"""原型桥接层测试的公共夹具：落盘目录只由注入的 租户 + 项目 + 原型 id 推导。"""

from __future__ import annotations

import pytest


@pytest.fixture()
def run_context(tmp_path, monkeypatch):
    """把数据根指向临时目录并注入本次运行，返回本次落盘目录。"""
    from app.prototype import paths

    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path)
    monkeypatch.setenv("PROTOTYPE_TENANT_ID", "u")
    monkeypatch.setenv("PROTOTYPE_PROJECT_ID", "proj")
    monkeypatch.setenv("PROTOTYPE_ID", "p")
    return paths.prototype_dir("u", "proj", "p")
