"""Regression: a failed generation replace must restore the previous artifacts.

promote_generation_staging 是落盘入口，回滚逻辑在 replace_generation_files：
先把现有 config/pages 移到 .staging 备份，再装入新产物；任一移动失败就把
已装好的删掉、备份搬回原位并清理 staging 目录。这里让第二次移动抛错，确认旧
文件被恢复、staging 目录不残留。
"""

from __future__ import annotations

import shutil

import pytest
from app.models import Prototype
from app.prototype.core import project_config
from app.services import prototype_service


def _write_config(root, text: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / project_config.CONFIG_NAME).write_text(text, encoding="utf-8")


def test_promote_rolls_back_when_second_move_fails(tmp_path, monkeypatch):
    prototype = Prototype(id="prt_w5", tenant_id="tenant_w5", project_id="prj_w5", name="rollback")
    base = prototype_service.dir_for(prototype)
    stage = tmp_path / "stage"
    _write_config(base, "old")
    _write_config(stage, "new")

    real_move = shutil.move
    calls = {"count": 0}

    def flaky_move(src, dst, *args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 2:
            raise OSError("synthetic second move failure")
        return real_move(src, dst, *args, **kwargs)

    monkeypatch.setattr(prototype_service.prototype_generation_staging.shutil, "move", flaky_move)

    with pytest.raises(OSError, match="synthetic second move failure"):
        prototype_service.promote_generation_staging(prototype, stage, "run-w5")

    assert (base / project_config.CONFIG_NAME).read_text(encoding="utf-8") == "old"
    assert not stage.exists()
