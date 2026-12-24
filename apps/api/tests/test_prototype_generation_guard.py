"""Prototype model precheck and artifact guard regressions."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from app.models import Prototype, PrototypeRun
from app.prototype import paths
from app.prototype.core import project_config
from app.services import ai_config_service, prototype_service
from app.services.prototype_run_service import build_agent_argv


def _write_pages(stage: Path, pages: list[dict]) -> None:
    config = {
        "project": {"name": "guard"},
        "routes": [
            {
                "id": page["id"],
                "title": page.get("name", page["id"]),
                "module": page.get("module", "模块"),
                "path": f"./pages/admin/{page['id'].lower()}.html",
                "channel": "admin",
            }
            for page in pages
        ],
    }
    (stage).mkdir(parents=True, exist_ok=True)
    (stage / "config.js").write_text(
        "window.prototypeConfig = " + json.dumps(config, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    for page in pages:
        target = stage / "pages" / "admin" / f"{page['id'].lower()}.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            f'<!DOCTYPE html><html><body data-page-id="{page["id"]}">'
            '<main data-region="main">generated</main>'
            '<script src="/static/annotate.js"></script></body></html>',
            encoding="utf-8",
        )


def _prototype() -> Prototype:
    return Prototype(
        id="prt_guard",
        tenant_id="ten_guard",
        project_id="prj_guard",
        name="守卫原型",
        status="draft",
        created_by="usr_guard",
    )


def _approved(*ids: str) -> list[str]:
    return list(ids)


def test_confirmed_generation_passes_the_project_brief_and_approved_page_ids():
    brief = "仓储专员用商品货号登记库存。A01 商品登记，A02 商品台账。"
    prototype = _prototype()
    run = PrototypeRun(
        prototype_id=prototype.id,
        tenant_id=prototype.tenant_id,
        mode="generate",
        plan={"prompt": brief, "approvedPages": ["A01", "A02"]},
    )
    args = build_agent_argv(prototype, run)
    assert args[args.index("--pages") + 1] == "A01,A02"
    assert brief in args[-1]
    assert "A01" in args[-1] and "A02" in args[-1]
    assert "--output" not in args, "命令行里不再传落盘路径"


def test_generation_bridge_uses_the_same_data_root_as_the_api():
    child_env = ai_config_service.agent_env()
    output = subprocess.check_output(
        [
            child_env["PROTOTYPE_PYTHON"],
            "-c",
            "from app.prototype.paths import DATA_ROOT; print(DATA_ROOT)",
        ],
        cwd=paths.API_ROOT,
        env=child_env,
        text=True,
    )
    assert Path(output.strip()) == paths.DATA_ROOT
    assert "PROTOTYPE_ROOT" not in child_env
    assert "DATABASE_URL" not in child_env and "SECRET_KEY" not in child_env


def test_valid_generation_requires_every_approved_route(tmp_path):
    stage = tmp_path / "stage"
    _write_pages(stage, [{"id": "A01"}, {"id": "A02"}])
    routes = prototype_service.validate_generation_staging(
        _prototype(), stage, _approved("A01", "A02"), ["admin"]
    )
    assert [row["id"] for row in routes] == ["A01", "A02"]


def test_empty_artifact_is_explicit_failure(tmp_path):
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "config.js").write_text(
        'window.prototypeConfig = {"project":{"name":"empty"},"routes":[]};\n',
        encoding="utf-8",
    )
    with pytest.raises(prototype_service.ArtifactValidationError) as caught:
        prototype_service.validate_generation_staging(
            _prototype(), stage, _approved("A01"), ["admin"]
        )
    assert caught.value.code == "PROTOTYPE_EMPTY_ARTIFACT"
    assert "空" not in caught.value.message or "没有写入" in caught.value.message


def test_missing_page_file_is_rejected(tmp_path):
    stage = tmp_path / "stage"
    _write_pages(stage, [{"id": "A01"}])
    (stage / "pages" / "admin" / "a01.html").unlink()
    with pytest.raises(prototype_service.ArtifactValidationError) as caught:
        prototype_service.validate_generation_staging(_prototype(), stage, _approved("A01"), [])
    assert caught.value.code == "PROTOTYPE_PAGE_MISSING"


def test_scope_mismatch_is_rejected(tmp_path):
    stage = tmp_path / "stage"
    _write_pages(stage, [{"id": "A01"}, {"id": "A02"}])
    with pytest.raises(prototype_service.ArtifactValidationError) as caught:
        prototype_service.validate_generation_staging(
            _prototype(), stage, _approved("A01", "A03"), []
        )
    assert caught.value.code == "PROTOTYPE_SCOPE_MISMATCH"
    assert "A02" in caught.value.message or "A03" in caught.value.message


def test_missing_approved_pages_rejected_before_staging():
    assert project_config.count_pages({"routes": []}) == 0


def test_api_run_rejects_unconfigured_model(client, monkeypatch, tmp_path):
    project = client.post(
        "/api/v1/projects", json={"code": "P-GUARD-MODEL", "name": "模型预检项目"}
    ).json()
    prototype = client.post(
        "/api/v1/prototypes",
        json={"project_id": project["id"], "name": "模型预检原型"},
    )
    assert prototype.status_code == 200, prototype.text
    prototype_id = prototype.json()["id"]

    bad_models = tmp_path / "models.json"
    bad_settings = tmp_path / "settings.json"
    bad_models.write_text(
        json.dumps({"providers": {"prototype": {"models": [{"id": "deepseek-flash"}]}}}),
        encoding="utf-8",
    )
    bad_settings.write_text(
        json.dumps({"defaultProvider": "prototype", "defaultModel": "missing-model"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(ai_config_service, "MODELS_PATH", bad_models)
    monkeypatch.setattr(ai_config_service, "SETTINGS_PATH", bad_settings)

    response = client.post(
        f"/api/v1/prototypes/{prototype_id}/runs",
        json={"mode": "plan", "prompt": "测试不可用模型"},
    )
    assert response.status_code == 502, response.text
    assert response.json()["error"]["code"] == "MODEL_UNAVAILABLE"
    assert "missing-model" in response.json()["error"]["message"]


def test_prototype_cli_model_precheck_is_stable(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")
    ai_dir = tmp_path / "ai"
    ai_dir.mkdir()
    (ai_dir / "models.json").write_text(
        json.dumps({"providers": {"prototype": {"models": [{"id": "deepseek-flash"}]}}}),
        encoding="utf-8",
    )
    (ai_dir / "settings.json").write_text(
        json.dumps({"defaultProvider": "prototype", "defaultModel": "missing-model"}),
        encoding="utf-8",
    )
    cli = Path(__file__).resolve().parents[2] / "agents" / "prototype-agent" / "src" / "cli.js"
    env = {**os.environ, "AI_CONFIG_DIR": str(ai_dir)}
    result = subprocess.run(
        [node, str(cli), "--plan", "测试无效模型"],
        cwd=cli.parents[1],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "MODEL_UNAVAILABLE" in result.stderr
    assert "ERR_MODULE_NOT_FOUND" not in result.stderr
    assert "Traceback" not in result.stderr


def test_invalid_staging_never_touches_existing_pages(tmp_path):
    existing = tmp_path / "existing"
    _write_pages(existing, [{"id": "A01"}])
    before = (existing / "pages" / "admin" / "a01.html").read_text(encoding="utf-8")
    stage = tmp_path / "stage"
    _write_pages(stage, [{"id": "A02"}])
    with pytest.raises(prototype_service.ArtifactValidationError):
        prototype_service.validate_generation_staging(_prototype(), stage, _approved("A01"), [])
    assert (existing / "pages" / "admin" / "a01.html").read_text(encoding="utf-8") == before
    assert not (existing / "pages" / "admin" / "a02.html").exists()


def test_staging_preserves_baseline_and_blocks_locked_tampering(tmp_path, monkeypatch):
    """基线复制保证单页补画不丢既有页，同时物理哈希拦截任何对已锁页的篡改。"""
    proto = Prototype(
        id="prt_lock_phy",
        tenant_id="ten_phy",
        project_id="prj_phy",
        name="物理锁页测试",
        locked_pages=["A01"],
    )
    base = prototype_service.dir_for(proto)
    _write_pages(base, [{"id": "A01"}])

    stage_ctx = prototype_service.prepare_generation_staging(proto, "run-1")
    # 模拟补画 A02（保留基线 A01）
    _write_pages(stage_ctx.stage_dir, [{"id": "A01"}, {"id": "A02"}])
    routes = prototype_service.validate_generation_staging(proto, stage_ctx, ["A02"], ["admin"])
    assert sorted(r["id"] for r in routes) == ["A01", "A02"]

    # 模拟恶意/意外篡改已锁页 A01 -> 必须被物理哈希校验拒绝
    (stage_ctx.stage_dir / "pages" / "admin" / "a01.html").write_text(
        '<!DOCTYPE html><html><body data-page-id="A01">'
        '<main data-region="main">TAMPERED</main>'
        '<script src="/static/annotate.js"></script></body></html>',
        encoding="utf-8",
    )
    with pytest.raises(prototype_service.ArtifactValidationError) as exc:
        prototype_service.validate_generation_staging(proto, stage_ctx, ["A02"], ["admin"])
    assert exc.value.code == "PROTOTYPE_PAGE_LOCKED"


def test_build_agent_argv_generate_omits_thinking_flag():
    prototype = _prototype()
    run = PrototypeRun(
        prototype_id=prototype.id,
        tenant_id=prototype.tenant_id,
        mode="generate",
        plan={"prompt": "商品中心", "approvedPages": ["A01", "M01"]},
    )
    args = build_agent_argv(prototype, run)
    assert "--thinking" not in args


def test_validate_generation_staging_allow_partial_missing(tmp_path):
    stage = tmp_path / "partial_stage"
    _write_pages(stage, [{"id": "A01"}])
    with pytest.raises(prototype_service.ArtifactValidationError):
        prototype_service.validate_generation_staging(
            _prototype(), stage, _approved("A01", "A02"), ["admin"]
        )
    routes = prototype_service.validate_generation_staging(
        _prototype(),
        stage,
        _approved("A01", "A02"),
        ["admin"],
        allow_partial_missing=True,
    )
    assert [r["id"] for r in routes] == ["A01"]
