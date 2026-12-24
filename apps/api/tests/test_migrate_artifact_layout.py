"""迁移脚本 scripts/migrate_artifact_layout.py 的临时库 + 临时目录自测。"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from app.core.db import engine
from app.models import (
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    ExportJob,
    Project,
    SourceBlob,
    SourceDocument,
    Tenant,
)
from sqlmodel import Session, select

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "migrate_artifact_layout.py"
# 子进程的“应用配置库”故意指向一个与测试库不同的名字，避免迁移脚本把测试库当主库。
DECOY_DATABASE_URL = "postgresql+psycopg://u:p@127.0.0.1:5434/ar_layout_fix2_env_default"


def _script_env(database_url: str | None = None) -> dict[str, str]:
    return {**os.environ, "DATABASE_URL": database_url or DECOY_DATABASE_URL}


def _load_script_module():
    spec = importlib.util.spec_from_file_location("migrate_artifact_layout", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run(args: list[str]) -> str:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env=_script_env(),
    )
    assert result.returncode == 0, f"脚本失败：{result.returncode}\n{result.stderr}"
    return result.stdout


def _seed(tmp_path: Path) -> dict[str, str]:
    """临时目录里造：1 个可归位导出任务、1 个歧义任务、1 条绝对路径原始资料。"""
    old_dir = tmp_path / "old-exports"
    other_dir = tmp_path / "other-exports"
    old_dir.mkdir()
    other_dir.mkdir()
    corpus = tmp_path / "corpus"
    (corpus / "客户资料").mkdir(parents=True)
    source_file = corpus / "客户资料" / "收款.xlsx"
    source_file.write_bytes(b"xlsx bytes")

    old_file = old_dir / "P-ART-requirement_spec-1.0.0-dov_abc.docx"
    old_file.write_bytes(b"old docx bytes")
    orphan = old_dir / "P-LOST-合同技术附件-R1-xxyyzz.docx"
    orphan.write_bytes(b"orphan bytes")
    dup_a = old_dir / "P-DUP-requirement_spec-1.0.0-dov_dup.docx"
    dup_a.write_bytes(b"version a")
    dup_b = other_dir / "P-DUP-requirement_spec-1.0.0-dov_dup.docx"
    dup_b.write_bytes(b"version b")

    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        project = Project(
            tenant_id=tenant.id,
            code="P-ART",
            name="迁移项目",
            stage="scoping",
            source_dir=str(corpus),
        )
        session.add(project)
        session.flush()
        template = DocumentTemplate(
            tenant_id=tenant.id, key="req_spec", name="需求规格书", kind="requirement_spec"
        )
        session.add(template)
        session.flush()
        manifest = DocumentManifest(
            tenant_id=tenant.id, project_id=project.id, template_id=template.id
        )
        session.add(manifest)
        session.flush()
        version = DocumentVersion(
            tenant_id=tenant.id,
            manifest_id=manifest.id,
            content_version="1.0.0",
            content_hash="h" * 64,
        )
        session.add(version)
        session.flush()
        job = ExportJob(
            tenant_id=tenant.id,
            document_version_id=version.id,
            format="docx",
            status="completed",
            file_path=str(old_file),
        )
        # 文件路径指向已不存在的位置：只能按文件名回查，命中两处同名不同内容 → 归不出
        ambiguous = ExportJob(
            tenant_id=tenant.id,
            document_version_id=version.id,
            format="docx",
            status="completed",
            file_path=str(tmp_path / "elsewhere" / dup_a.name),
        )
        session.add(job)
        session.add(ambiguous)
        blob = SourceBlob(
            tenant_id=tenant.id, sha256="b" * 64, size_bytes=10, first_seen_path=str(source_file)
        )
        session.add(blob)
        session.flush()
        document = SourceDocument(
            tenant_id=tenant.id,
            project_id=project.id,
            blob_id=blob.id,
            path=str(source_file),
            sha256="b" * 64,
            size_bytes=10,
            doc_type="xlsx",
        )
        session.add(document)
        session.commit()
        ids = {
            "job": job.id,
            "ambiguous_job": ambiguous.id,
            "project": project.id,
            "tenant": tenant.id,
            "document": document.id,
            "blob": blob.id,
        }
    return {
        **ids,
        "old_dir": str(old_dir),
        "other_dir": str(other_dir),
        "data_root": str(tmp_path / "data-root"),
        "corpus": str(corpus),
        "old_file": str(old_file),
        "ambiguous_file": str(tmp_path / "elsewhere" / dup_a.name),
        "orphan": str(orphan),
        "dup_a": str(dup_a),
        "dup_b": str(dup_b),
        "source_file": str(source_file),
        "ai_src": str(tmp_path / "ai-src"),
        "ai_dst": str(tmp_path / "ai-dst"),
    }


def _common_args(seed: dict[str, str]) -> list[str]:
    return [
        "--db-url",
        os.environ["DATABASE_URL"],
        "--data-root",
        seed["data_root"],
        "--corpus-root",
        seed["corpus"],
        "--old-export-dir",
        seed["old_dir"],
        "--old-export-dir",
        seed["other_dir"],
        "--ai-src",
        seed["ai_src"],
        "--ai-dst",
        seed["ai_dst"],
    ]


def test_dry_run_only_reports(client, tmp_path):
    seed = _seed(tmp_path)
    output = _run(_common_args(seed))
    assert "dry-run 只读对照" in output
    assert "共 1 个任务可归位" in output
    assert "多处同名且内容不同" in output
    assert Path(seed["old_file"]).is_file()
    assert Path(seed["orphan"]).is_file()
    with Session(engine) as session:
        job = session.get(ExportJob, seed["job"])
        assert job is not None and job.file_path == seed["old_file"]
        document = session.get(SourceDocument, seed["document"])
        assert document is not None and document.path == seed["source_file"]


def test_execute_moves_updates_db_and_is_idempotent(client, tmp_path):
    seed = _seed(tmp_path)
    # 模型配置源目录：普通文件即可，绝不使用真实密钥
    ai_src = Path(seed["ai_src"])
    ai_src.mkdir()
    (ai_src / "models.json").write_text("{}", encoding="utf-8")

    output = _run([*_common_args(seed), "--execute"])
    assert "已更新 1 个 export_job 记录" in output

    moved = (
        Path(seed["data_root"])
        / "tenants"
        / seed["tenant"]
        / "projects"
        / seed["project"]
        / "exports"
        / Path(seed["old_file"]).name
    )
    assert moved.is_file() and moved.read_bytes() == b"old docx bytes"
    assert not Path(seed["old_file"]).exists()
    # 孤儿与歧义文件都留在原地
    assert Path(seed["orphan"]).is_file()
    assert Path(seed["dup_a"]).is_file()
    assert Path(seed["dup_b"]).is_file()
    with Session(engine) as session:
        job = session.get(ExportJob, seed["job"])
        assert job is not None
        assert job.file_path == (
            f"tenants/{seed['tenant']}/projects/{seed['project']}/exports/{moved.name}"
        )
        ambiguous = session.get(ExportJob, seed["ambiguous_job"])
        assert ambiguous is not None
        assert ambiguous.file_path == seed["ambiguous_file"]
        document = session.get(SourceDocument, seed["document"])
        assert document is not None and document.path == "客户资料/收款.xlsx"
        blob = session.get(SourceBlob, seed["blob"])
        assert blob is not None and blob.first_seen_path == "客户资料/收款.xlsx"
        project = session.get(Project, seed["project"])
        assert project is not None and project.source_dir == "."

    assert (Path(seed["ai_dst"]) / "models.json").is_file()
    assert not Path(seed["ai_src"]).exists()

    # 复跑：幂等，可归位为 0，不再删任何东西
    output = _run([*_common_args(seed), "--execute"])
    assert "共 0 个任务可归位" in output
    assert "文件缺失" not in output
    assert moved.is_file()


def _run_result(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env=_script_env(),
    )


def test_ai_move_copies_into_existing_empty_dir(client, tmp_path):
    seed = _seed(tmp_path)
    ai_src = Path(seed["ai_src"])
    ai_src.mkdir()
    (ai_src / "models.json").write_text('{"model": "x"}', encoding="utf-8")
    (ai_src / "settings.json").write_text("{}", encoding="utf-8")
    ai_dst = Path(seed["ai_dst"])
    ai_dst.mkdir()

    output = _run([*_common_args(seed), "--execute"])
    assert "已复制 2 个文件、0 个文件原本已就位" in output
    assert "models.json：已复制并校验" in output
    assert "settings.json：已复制并校验" in output
    assert (ai_dst / "models.json").is_file()
    assert (ai_dst / "settings.json").is_file()
    assert not ai_src.exists()


def test_ai_move_keeps_identical_file_and_copies_missing(client, tmp_path):
    seed = _seed(tmp_path)
    ai_src = Path(seed["ai_src"])
    ai_src.mkdir()
    (ai_src / "models.json").write_text('{"model": "x"}', encoding="utf-8")
    (ai_src / "settings.json").write_text("{}", encoding="utf-8")
    ai_dst = Path(seed["ai_dst"])
    ai_dst.mkdir()
    (ai_dst / "models.json").write_text('{"model": "x"}', encoding="utf-8")

    output = _run([*_common_args(seed), "--execute"])
    assert "已复制 1 个文件、1 个文件原本已就位" in output
    assert "models.json：已就位" in output
    assert "settings.json：已复制并校验" in output
    assert (ai_dst / "settings.json").is_file()
    assert not ai_src.exists()


def test_ai_move_conflict_stops_before_any_change_and_reports_names(client, tmp_path):
    seed = _seed(tmp_path)
    ai_src = Path(seed["ai_src"])
    ai_src.mkdir()
    (ai_src / "models.json").write_text('{"model": "src"}', encoding="utf-8")
    (ai_src / "settings.json").write_text("{}", encoding="utf-8")
    ai_dst = Path(seed["ai_dst"])
    ai_dst.mkdir()
    (ai_dst / "models.json").write_text('{"model": "dst"}', encoding="utf-8")

    # dry-run 也要逐文件给出「冲突」结论。
    dry = _run(_common_args(seed))
    assert "models.json：冲突" in dry
    assert "settings.json：待复制" in dry

    result = _run_result([*_common_args(seed), "--execute"])
    assert result.returncode != 0
    # 冲突清单进报告（stdout），且只报文件名、不打印内容。
    assert "未做任何改动" in result.stdout
    assert "models.json" in result.stdout
    assert '{"model"' not in result.stdout
    assert '{"model"' not in result.stderr
    assert (ai_src / "models.json").is_file()
    assert (ai_src / "settings.json").is_file()
    assert (ai_dst / "models.json").read_text(encoding="utf-8") == '{"model": "dst"}'
    assert not (ai_dst / "settings.json").exists()

    # 冲突在任何写库、搬文件之前就停下：导出源文件和库记录都保持原状。
    assert Path(seed["old_file"]).is_file()
    assert not any(Path(seed["data_root"]).rglob("*"))
    with Session(engine) as session:
        job = session.get(ExportJob, seed["job"])
        assert job is not None and job.file_path == seed["old_file"]


def test_multiple_jobs_pointing_at_one_file_do_not_crash(client, tmp_path):
    seed = _seed(tmp_path)
    with Session(engine) as session:
        original = session.get(ExportJob, seed["job"])
        assert original is not None
        session.add(
            ExportJob(
                tenant_id=original.tenant_id,
                document_version_id=original.document_version_id,
                format="docx",
                status="completed",
                file_path=seed["old_file"],
            )
        )
        session.commit()

    output = _run([*_common_args(seed), "--execute"])
    assert "已更新 2 个 export_job 记录" in output
    assert not Path(seed["old_file"]).exists()


def test_absolute_source_path_outside_corpus_is_listed(client, tmp_path):
    seed = _seed(tmp_path)
    outside = tmp_path / "外部资料" / "外部.xlsx"
    outside.parent.mkdir()
    outside.write_bytes(b"outside")
    with Session(engine) as session:
        original = session.get(SourceDocument, seed["document"])
        assert original is not None
        blob = SourceBlob(
            tenant_id=original.tenant_id,
            sha256="c" * 64,
            size_bytes=7,
            first_seen_path=str(outside),
        )
        session.add(blob)
        session.flush()
        session.add(
            SourceDocument(
                tenant_id=original.tenant_id,
                project_id=original.project_id,
                blob_id=blob.id,
                path=str(outside),
                sha256="c" * 64,
                size_bytes=7,
                doc_type="xlsx",
            )
        )
        session.commit()

    output = _run(_common_args(seed))
    assert "原始资料路径无法转换" in output
    assert str(outside) in output


FIX3_PG = "postgresql+psycopg://u:p@127.0.0.1:5434"


def _fake_repo(tmp_path: Path, env_lines: str) -> Path:
    """临时假仓库：只在 apps/api/.env 里写配置，验证脚本不依赖 CWD 找配置。"""
    repo = tmp_path / "repo"
    api_dir = repo / "apps" / "api"
    api_dir.mkdir(parents=True)
    (api_dir / ".env").write_text(env_lines, encoding="utf-8")
    return repo


def test_default_database_url_reads_repo_root_env_file(client, tmp_path, monkeypatch):
    """只写 apps/api/.env、不设环境变量：脚本按仓库根定位 .env，guard 拦下该库名。"""
    module = _load_script_module()
    repo = _fake_repo(tmp_path, f"DATABASE_URL={FIX3_PG}/ar_layout_fix3_dotenv\n")
    monkeypatch.setattr(module, "REPO_ROOT", repo)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    assert module.default_database_url() == f"{FIX3_PG}/ar_layout_fix3_dotenv"
    with pytest.raises(SystemExit, match="应用主库"):
        module.guard_primary_db(f"{FIX3_PG}/ar_layout_fix3_dotenv", allow=False)


def test_guard_primary_db_uses_effective_environment_database(client, monkeypatch):
    """主库保护拦生效配置库；其它库名放行。"""
    env_url = f"{FIX3_PG}/ar_layout_fix3_env_primary"
    module = _load_script_module()
    monkeypatch.setenv("DATABASE_URL", env_url)

    assert module.default_database_url() == env_url
    with pytest.raises(SystemExit, match="应用主库"):
        module.guard_primary_db(env_url, allow=False)
    module.guard_primary_db(f"{FIX3_PG}/ar_layout_fix3_secondary", allow=False)


def test_guard_primary_db_also_refuses_builtin_default_database(client, monkeypatch):
    """环境变量指向克隆库时，内置默认主库仍被拦；真正的临时库放行。"""
    from app.core.config import Settings

    module = _load_script_module()
    monkeypatch.setenv("DATABASE_URL", f"{FIX3_PG}/ar_layout_fix3_clone")
    builtin = str(Settings.model_fields["DATABASE_URL"].default)

    with pytest.raises(SystemExit, match="内置默认主库"):
        module.guard_primary_db(builtin, allow=False)
    module.guard_primary_db(f"{FIX3_PG}/ar_layout_fix3_scratch", allow=False)


def test_execute_refuses_configured_primary_database(client):
    primary = f"{FIX3_PG}/ar_layout_fix3_env_primary"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--execute", "--db-url", primary],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env=_script_env(primary),
    )
    assert result.returncode != 0
    assert "应用主库" in result.stderr
    assert "--allow-primary-db" in result.stderr


def test_default_values_read_env_file_and_environment(client, tmp_path, monkeypatch):
    """四个默认值在「只有 .env」与「只有环境变量」下都取到对应值，相对值按各自基准解析。"""
    from app.prototype import paths

    module = _load_script_module()
    for name in ("DATABASE_URL", "CORPUS_ROOT", "DATA_ROOT", "AI_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)

    # 只有 .env：数据根相对值按仓库根解析，AI 配置目录相对值按 apps/api 解析。
    repo = _fake_repo(
        tmp_path,
        f"DATABASE_URL={FIX3_PG}/ar_layout_fix3_dotenv\n"
        "CORPUS_ROOT=/tmp/ar-layout-fix3-corpus\n"
        "DATA_ROOT=fix3-dotenv-data\n"
        "AI_CONFIG_DIR=fix3-dotenv-ai\n",
    )
    monkeypatch.setattr(module, "REPO_ROOT", repo)
    assert module.default_database_url() == f"{FIX3_PG}/ar_layout_fix3_dotenv"
    assert module.default_corpus_root() == "/tmp/ar-layout-fix3-corpus"
    assert module.default_data_root() == str(paths.REPO_ROOT / "fix3-dotenv-data")
    assert module.default_ai_config_dir() == str(paths.API_ROOT / "fix3-dotenv-ai")

    # 只有环境变量：.env 不存在（假仓库根无 .env），四项全部取环境变量。
    monkeypatch.setattr(module, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"{FIX3_PG}/ar_layout_fix3_envdb")
    monkeypatch.setenv("CORPUS_ROOT", "/tmp/ar-layout-fix3-corpus-env")
    monkeypatch.setenv("DATA_ROOT", "fix3-env-data")
    monkeypatch.setenv("AI_CONFIG_DIR", "fix3-env-ai")
    assert module.default_database_url() == f"{FIX3_PG}/ar_layout_fix3_envdb"
    assert module.default_corpus_root() == "/tmp/ar-layout-fix3-corpus-env"
    assert module.default_data_root() == str(paths.REPO_ROOT / "fix3-env-data")
    assert module.default_ai_config_dir() == str(paths.API_ROOT / "fix3-env-ai")


def test_default_ai_config_dir_falls_back_to_data_root(client, tmp_path, monkeypatch):
    """AI 配置目录未配置时回退到 <数据根>/ai，与 app.prototype.paths 同口径。"""
    module = _load_script_module()
    monkeypatch.delenv("AI_CONFIG_DIR", raising=False)
    data_root = tmp_path / "fallback-data"
    monkeypatch.setenv("DATA_ROOT", str(data_root))

    assert module.default_ai_config_dir() == str(data_root / "ai")


def test_ai_copy_failure_rolls_back_partial_file_and_retry_succeeds(client, tmp_path, monkeypatch):
    module = _load_script_module()
    ai_src = tmp_path / "ai-src"
    ai_dst = tmp_path / "ai-dst"
    ai_src.mkdir()
    (ai_src / "models.json").write_text('{"model": "x"}', encoding="utf-8")
    (ai_src / "settings.json").write_text("{}", encoding="utf-8")
    real_copy2 = module.shutil.copy2

    def partial_copy(source, target):
        Path(target).write_bytes(Path(source).read_bytes()[:5])
        raise OSError("磁盘已满")

    monkeypatch.setattr(module.shutil, "copy2", partial_copy)
    first = module.Report()
    module.plan_ai_files(ai_src, ai_dst, first)
    with pytest.raises(OSError, match="磁盘已满"):
        module.apply_ai_move(ai_src, ai_dst, first)
    assert "AI 配置未动" in first.ai_done
    assert not any(item.is_file() for item in ai_dst.rglob("*"))
    assert (ai_src / "models.json").is_file()
    assert (ai_src / "settings.json").is_file()

    # 复跑：目标没有半截文件，不会被误判成冲突，正常搬完。
    monkeypatch.setattr(module.shutil, "copy2", real_copy2)
    second = module.Report()
    module.plan_ai_files(ai_src, ai_dst, second)
    assert module.AI_CONFLICT not in [status for _, status in second.ai_plan]
    module.apply_ai_move(ai_src, ai_dst, second)
    assert (ai_dst / "models.json").read_text(encoding="utf-8") == '{"model": "x"}'
    assert not ai_src.exists()


def test_ai_rmtree_failure_keeps_report_consistent(client, tmp_path, monkeypatch):
    """删源失败时逐文件行已写「已复制并校验」，与汇总行说的是同一件事。"""
    module = _load_script_module()
    ai_src = tmp_path / "ai-src"
    ai_dst = tmp_path / "ai-dst"
    ai_src.mkdir()
    (ai_src / "models.json").write_text('{"model": "x"}', encoding="utf-8")

    def refuse_rmtree(path, *args, **kwargs):
        raise OSError("目录被占用")

    monkeypatch.setattr(module.shutil, "rmtree", refuse_rmtree)
    report = module.Report()
    module.plan_ai_files(ai_src, ai_dst, report)
    with pytest.raises(OSError, match="目录被占用"):
        module.apply_ai_move(ai_src, ai_dst, report)

    assert report.ai_plan == [("models.json", module.AI_COPIED)]
    assert "请人工核对" in report.ai_done
    assert (ai_dst / "models.json").read_text(encoding="utf-8") == '{"model": "x"}'
    assert ai_src.is_dir() and (ai_src / "models.json").is_file()


def test_ai_copy_failure_after_exports_reports_what_already_changed(
    client, tmp_path, monkeypatch, capsys
):
    seed = _seed(tmp_path)
    ai_src = Path(seed["ai_src"])
    ai_src.mkdir()
    (ai_src / "models.json").write_text('{"model": "x"}', encoding="utf-8")
    ai_dst = Path(seed["ai_dst"])
    module = _load_script_module()
    # 测试进程里配置库就是测试库；模拟“配置主库另有其库”，让 guard 放行。
    monkeypatch.setattr(module, "default_database_url", lambda: DECOY_DATABASE_URL)
    real_copy2 = module.shutil.copy2

    def fail_ai_copy(source, target):
        if Path(target).is_relative_to(ai_dst):
            Path(target).write_bytes(b"partial")
            raise OSError("磁盘已满")
        return real_copy2(source, target)

    monkeypatch.setattr(module.shutil, "copy2", fail_ai_copy)
    with pytest.raises(OSError, match="磁盘已满"):
        module.main([*_common_args(seed), "--execute"])

    output = capsys.readouterr().out
    assert "导出归位已完成" in output
    assert "AI 配置未动" in output
    moved = (
        Path(seed["data_root"])
        / "tenants"
        / seed["tenant"]
        / "projects"
        / seed["project"]
        / "exports"
        / Path(seed["old_file"]).name
    )
    assert moved.is_file()
    assert not Path(seed["old_file"]).exists()
    with Session(engine) as session:
        job = session.get(ExportJob, seed["job"])
        assert job is not None
        assert job.file_path == (
            f"tenants/{seed['tenant']}/projects/{seed['project']}/exports/{moved.name}"
        )
    assert (ai_src / "models.json").is_file()
    assert not any(item.is_file() for item in ai_dst.rglob("*"))


def _replace_arg(args: list[str], flag: str, value: str) -> list[str]:
    updated = list(args)
    updated[updated.index(flag) + 1] = value
    return updated


@pytest.mark.parametrize("nested", ["dst_in_src", "src_in_dst"])
def test_ai_paths_containing_each_other_are_rejected(client, tmp_path, nested):
    seed = _seed(tmp_path)
    if nested == "dst_in_src":
        ai_src = Path(seed["ai_src"])
        ai_dst = ai_src / "nested"
    else:
        ai_dst = Path(seed["ai_dst"])
        ai_src = ai_dst / "nested"
    ai_src.mkdir(parents=True)
    (ai_src / "models.json").write_text("{}", encoding="utf-8")

    args = _replace_arg(_common_args(seed), "--ai-src", str(ai_src))
    args = _replace_arg(args, "--ai-dst", str(ai_dst))
    result = _run_result([*args, "--execute"])

    assert result.returncode != 0
    assert "互相包含" in result.stderr
    assert (ai_src / "models.json").is_file()
    assert Path(seed["old_file"]).is_file()
    with Session(engine) as session:
        job = session.get(ExportJob, seed["job"])
        assert job is not None and job.file_path == seed["old_file"]
