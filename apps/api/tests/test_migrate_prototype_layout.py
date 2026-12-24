"""迁移脚本 scripts/migrate_prototype_layout.py 的临时库 + 临时目录自测。"""

import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from app.core.db import engine
from app.models import Project, Prototype, PrototypeAnnotation, PrototypeRun, Tenant
from sqlalchemy import insert, make_url, text
from sqlmodel import Session

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "migrate_prototype_layout.py"
# 子进程的“应用配置库”故意指向一个与测试库不同的名字，避免迁移脚本把测试库当主库。
DECOY_DATABASE_URL = "postgresql+psycopg://u:p@127.0.0.1:5434/ar_layout_lane2_env_default"
BUILTIN_DEFAULT_URL = "postgresql+psycopg://u:p@127.0.0.1:5434/atomicreq"


def _script_env(database_url: str | None = None) -> dict[str, str]:
    return {**os.environ, "DATABASE_URL": database_url or DECOY_DATABASE_URL}


def _load_script_module():
    spec = importlib.util.spec_from_file_location("migrate_prototype_layout", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _run(args: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env=env or _script_env(),
    )


def _snapshot(*roots: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for root in roots:
        for item in sorted(root.rglob("*")):
            if item.is_file():
                result[str(item)] = hashlib.sha256(item.read_bytes()).hexdigest()
    return result


def _seed(tmp_path: Path) -> dict[str, str]:
    """临时目录里造：可归位、已就位、冲突、源缺失各 1 个原型，外加 1 条无项目草稿和孤儿目录。"""
    old_root = tmp_path / "old-prototypes"
    data_root = tmp_path / "data-root"

    def make_proto(name: str, body: str) -> None:
        (old_root / "ten" / name / "pages" / "admin").mkdir(parents=True)
        (old_root / "ten" / name / "config.js").write_text(f"// {body}\n", encoding="utf-8")
        (old_root / "ten" / name / "pages" / "admin" / "a01.html").write_text(
            body, encoding="utf-8"
        )

    make_proto("prt_move", "可归位")
    make_proto("prt_inplace", "已就位")
    make_proto("prt_conflict", "源内容")
    make_proto("prt_draft", "无项目草稿")
    (old_root / "ten" / "prt_orphan").mkdir(parents=True)
    (old_root / "ten" / "prt_orphan" / "config.js").write_text("孤儿\n", encoding="utf-8")
    (old_root / "other" / "prt_x").mkdir(parents=True)

    # 目标侧：已就位（与源一致）、冲突（同名文件内容不同）
    for name, body in (("prt_inplace", "已就位"), ("prt_conflict", "目标内容不同")):
        target = data_root / "tenants" / "ten" / "projects" / "prj" / "prototypes" / name
        (target / "pages" / "admin").mkdir(parents=True)
        (target / "config.js").write_text(f"// {body}\n", encoding="utf-8")
        (target / "pages" / "admin" / "a01.html").write_text(body, encoding="utf-8")

    with Session(engine) as session:
        # 测试库按新模型建表（project_id NOT NULL）；迁移前的库可空，这里还原成可空才能造草稿
        session.execute(text("ALTER TABLE prototype ALTER COLUMN project_id DROP NOT NULL"))
        tenant = Tenant(id="ten", code="ten", name="迁移租户")
        project = Project(id="prj", tenant_id="ten", code="P-MIG", name="迁移项目", stage="scoping")
        session.add(tenant)
        session.flush()
        session.add(project)
        session.flush()
        for pid, name in (
            ("prt_move", "可归位"),
            ("prt_inplace", "已就位"),
            ("prt_conflict", "冲突"),
            ("prt_missing", "源缺失"),
        ):
            session.add(Prototype(id=pid, tenant_id="ten", project_id="prj", name=name))
        session.flush()
        # 模型 project_id 已必填 str，迁移前的无项目草稿只能走 Core insert 写出 NULL 行
        session.execute(
            insert(Prototype).values(
                id="prt_draft", tenant_id="ten", project_id=None, name="无项目草稿"
            )
        )
        session.add(
            PrototypeRun(id="prun_draft", prototype_id="prt_draft", tenant_id="ten", mode="plan")
        )
        session.add(
            PrototypeAnnotation(
                id="pan_draft",
                prototype_id="prt_draft",
                tenant_id="ten",
                page_id="A01",
                selector="body",
            )
        )
        session.commit()
    return {"old_root": str(old_root), "data_root": str(data_root)}


def _args(seed: dict[str, str], *extra: str) -> list[str]:
    return [
        "--db-url",
        os.environ["DATABASE_URL"],
        "--data-root",
        seed["data_root"],
        "--old-root",
        seed["old_root"],
        *extra,
    ]


def _rows(table: str) -> list[str]:
    with Session(engine) as session:
        return sorted(str(row[0]) for row in session.execute(text(f"SELECT id FROM {table}")).all())


def _orphan_block(stdout: str) -> str:
    """提取「孤儿目录」清单段的文本，供断言草稿磁盘目录是否进清单。"""
    return stdout.split("## 孤儿目录", 1)[1].split("## 无项目草稿", 1)[0]


def test_dry_run_is_read_only_and_prints_mapping(tmp_path):
    seed = _seed(tmp_path)
    before = _snapshot(Path(seed["old_root"]), Path(seed["data_root"]))

    result = _run(_args(seed))

    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "prt_move" in out and "可归位" in out
    assert "prt_missing：源目录缺失" in out
    assert "prt_conflict：同名文件内容不同" in out
    assert "prt_orphan" in out and "other/prt_x" in out
    # 被删草稿的磁盘目录按定义已是孤儿，必须出现在孤儿清单里
    assert str(Path(seed["old_root"]) / "ten" / "prt_draft") in _orphan_block(out)
    assert "共 3 个孤儿目录" in out
    assert "运行 1 条、标注 1 条" in out
    assert "前置条件：不满足（还有 1 条 project_id 为空）" in out
    assert "dry-run 只读对照" in out
    assert _snapshot(Path(seed["old_root"]), Path(seed["data_root"])) == before
    assert _rows("prototype") == [
        "prt_conflict",
        "prt_draft",
        "prt_inplace",
        "prt_missing",
        "prt_move",
    ]
    assert _rows("prototype_run") == ["prun_draft"]
    assert _rows("prototype_annotation") == ["pan_draft"]


def test_execute_moves_then_deletes_sources_and_lists_orphans(tmp_path):
    seed = _seed(tmp_path)
    old_root = Path(seed["old_root"])
    data_root = Path(seed["data_root"])
    moved = data_root / "tenants" / "ten" / "projects" / "prj" / "prototypes" / "prt_move"

    result = _run(_args(seed, "--execute"))

    assert result.returncode == 0, result.stderr
    assert (moved / "pages" / "admin" / "a01.html").read_text(encoding="utf-8") == "可归位"
    assert (moved / "config.js").read_text(encoding="utf-8") == "// 可归位\n"
    assert not (old_root / "ten" / "prt_move").exists(), "校验一致后源目录应删除"
    assert not (old_root / "ten" / "prt_inplace").exists(), "已就位的源目录也应删除"
    # 对不上的不删；孤儿只列清单
    assert (old_root / "ten" / "prt_conflict" / "pages" / "admin" / "a01.html").is_file()
    assert (old_root / "ten" / "prt_orphan" / "config.js").is_file()
    assert (old_root / "other" / "prt_x").is_dir()
    # 草稿记录已删，它的磁盘目录不删，但必须列进孤儿清单
    assert (old_root / "ten" / "prt_draft").is_dir()
    assert str(old_root / "ten" / "prt_draft") in _orphan_block(result.stdout)
    # 草稿连同运行、标注一并删除
    assert _rows("prototype") == ["prt_conflict", "prt_inplace", "prt_missing", "prt_move"]
    assert _rows("prototype_run") == []
    assert _rows("prototype_annotation") == []
    assert "前置条件：满足" in result.stdout
    assert "已删除 1 条无项目草稿及其运行、标注" in result.stdout

    again = _run(_args(seed))
    assert again.returncode == 0, again.stderr
    assert "共 0 个原型目录可归位" in again.stdout
    assert "共 0 条无项目草稿" in again.stdout
    assert "前置条件：满足" in again.stdout


@pytest.mark.parametrize(
    "env_url,target_url",
    [
        (DECOY_DATABASE_URL, DECOY_DATABASE_URL),  # 目标库 == 生效配置
        (DECOY_DATABASE_URL, BUILTIN_DEFAULT_URL),  # 目标库 == Settings 内置默认
    ],
)
def test_execute_refuses_primary_db(tmp_path, env_url, target_url):
    seed = _seed(tmp_path)
    before = _snapshot(Path(seed["old_root"]), Path(seed["data_root"]))
    args = ["--db-url", target_url, *(_args(seed)[2:]), "--execute"]

    result = _run(args, env=_script_env(env_url))

    assert result.returncode != 0
    assert "拒绝" in result.stderr
    assert _snapshot(Path(seed["old_root"]), Path(seed["data_root"])) == before
    assert "prt_draft" in _rows("prototype")


def test_copy_failure_leaves_no_residue_and_rerun_completes(tmp_path, monkeypatch):
    """复制中途失败：源完整、正式目录与临时目录都不留残留；修好后重跑一次搬完。"""
    module = _load_script_module()
    source = tmp_path / "src"
    target = tmp_path / "tenants" / "ten" / "projects" / "prj" / "prototypes" / "prt_x"
    (source / "pages").mkdir(parents=True)
    (source / "config.js").write_text("c", encoding="utf-8")
    (source / "pages" / "a01.html").write_text("a", encoding="utf-8")
    move = module.Move("prt_x", "ten", "prj", "x", source, target, 2)
    real = module.sha256_of
    calls = {"n": 0}

    def flaky(path: Path) -> str:
        calls["n"] += 1
        return "坏校验" if calls["n"] == 2 else real(path)

    monkeypatch.setattr(module, "sha256_of", flaky)
    reason = module.copy_tree_verified(move)

    assert "校验不一致" in reason
    assert not target.exists(), "失败不能留下正式目录"
    assert not module._tmp_target(target).exists(), "失败必须回滚临时目录"
    assert (source / "config.js").is_file() and (source / "pages" / "a01.html").is_file()

    # 修好原因后重跑一次搬完，源在复制阶段不受影响（删源是后续步骤）
    monkeypatch.setattr(module, "sha256_of", real)
    assert module.copy_tree_verified(move) == ""
    assert (target / "config.js").read_text(encoding="utf-8") == "c"
    assert (target / "pages" / "a01.html").read_text(encoding="utf-8") == "a"
    assert not module._tmp_target(target).exists()


def test_rerun_after_stale_temp_dir_completes_move(tmp_path):
    """上次被强杀只留下半截临时目录：重跑先清掉残留，正式目录要么不存在要么完整。"""
    seed = _seed(tmp_path)
    old_root = Path(seed["old_root"])
    target = (
        Path(seed["data_root"]) / "tenants" / "ten" / "projects" / "prj" / "prototypes" / "prt_move"
    )
    stale = target.with_name(f".{target.name}.migrating")
    (stale / "pages").mkdir(parents=True)
    (stale / "config.js").write_text("半截文件", encoding="utf-8")

    result = _run(_args(seed, "--execute"))

    assert result.returncode == 0, result.stderr
    assert not stale.exists(), "重跑应清掉自己残留的临时目录"
    assert (target / "config.js").read_text(encoding="utf-8") == "// 可归位\n"
    assert (target / "pages" / "admin" / "a01.html").read_text(encoding="utf-8") == "可归位"
    assert not (old_root / "ten" / "prt_move").exists()


def test_execute_moves_source_with_only_empty_dirs(tmp_path):
    """源目录没有任何文件（完全空、或只有空的子目录）也能搬完，源被删、空结构保留。"""
    seed = _seed(tmp_path)
    old_root = Path(seed["old_root"])
    data_root = Path(seed["data_root"])
    (old_root / "ten" / "prt_empty").mkdir(parents=True)
    (old_root / "ten" / "prt_subdirs" / "pages" / "admin").mkdir(parents=True)
    (old_root / "ten" / "prt_subdirs" / "empty").mkdir(parents=True)
    with Session(engine) as session:
        session.add(Prototype(id="prt_empty", tenant_id="ten", project_id="prj", name="空目录原型"))
        session.add(
            Prototype(id="prt_subdirs", tenant_id="ten", project_id="prj", name="空子目录原型")
        )
        session.commit()

    result = _run(_args(seed, "--execute"))

    assert result.returncode == 0, result.stderr
    base = data_root / "tenants" / "ten" / "projects" / "prj" / "prototypes"
    assert (base / "prt_empty").is_dir(), "完全空的源目录也应被搬成目标目录"
    assert (base / "prt_subdirs" / "pages" / "admin").is_dir()
    assert (base / "prt_subdirs" / "empty").is_dir()
    assert not (old_root / "ten" / "prt_empty").exists(), "搬完后空源目录应被删除"
    assert not (old_root / "ten" / "prt_subdirs").exists()


def test_conflicting_target_is_untouched(tmp_path):
    """目标已存在且内容不同或有源里没有的多余文件 → 判冲突，源和目标都不动。"""
    module = _load_script_module()
    source = tmp_path / "src"
    target = tmp_path / "dst"
    source.mkdir()
    target.mkdir()
    (source / "a.html").write_text("源", encoding="utf-8")
    (target / "a.html").write_text("目标不同", encoding="utf-8")

    # 场景一：同名文件内容不同
    state, note = module.compare_trees(source, target)
    assert state == "conflict" and "同名文件内容不同" in note
    # 场景二：目标多出源里没有的文件
    (target / "a.html").write_text("源", encoding="utf-8")
    (target / "extra.html").write_text("多余", encoding="utf-8")
    state, note = module.compare_trees(source, target)
    assert state == "conflict" and "多出" in note

    # 计划后目标仍存在且内容不同时，copy_tree_verified 也不能拿临时目录盖掉它
    (target / "extra.html").unlink()
    (target / "a.html").write_text("目标不同", encoding="utf-8")
    before = _snapshot(source, target)
    reason = module.copy_tree_verified(module.Move("prt_x", "ten", "prj", "x", source, target, 1))
    assert "已存在" in reason
    assert _snapshot(source, target) == before
    assert not module._tmp_target(target).exists()


def test_in_place_source_kept_when_target_changed_after_plan(tmp_path):
    """in_place 的源目录删前也复检：目标计划后被改动就保留源目录，口径与 moves 一致。"""
    module = _load_script_module()
    source = tmp_path / "src"
    target = tmp_path / "dst"
    source.mkdir()
    target.mkdir()
    (source / "a.html").write_text("源", encoding="utf-8")
    (target / "a.html").write_text("已就位", encoding="utf-8")
    report = module.Report(in_place=[module.Move("prt_x", "ten", "prj", "x", source, target, 1)])
    (target / "a.html").write_text("目标被改", encoding="utf-8")  # 模拟计划后被改动

    module.delete_sources(report)

    assert source.is_dir(), "删前复检不通过时源目录必须保留"
    assert (target / "a.html").read_text(encoding="utf-8") == "目标被改"
    assert report.deleted_sources == 0
    assert any("复检" in note for _, note in report.failed)


def test_refuses_when_role_cannot_bypass_rls(tmp_path):
    """非超级用户、无 BYPASSRLS 的角色连上开了行级安全的库：必须拒绝并给中文说明。"""
    seed = _seed(tmp_path)
    # 测试库默认角色是超级用户，照常工作
    ok = _run(_args(seed))
    assert ok.returncode == 0, ok.stderr

    url = make_url(os.environ["DATABASE_URL"])
    role = "mig_no_bypass"
    with engine.begin() as conn:
        conn.execute(text(f'DROP ROLE IF EXISTS "{role}"'))
        conn.execute(text(f"CREATE ROLE \"{role}\" LOGIN PASSWORD 'x'"))
    try:
        role_url = url.set(username=role, password="x").render_as_string(hide_password=False)
        result = _run(
            ["--db-url", role_url, "--data-root", seed["data_root"], "--old-root", seed["old_root"]]
        )
    finally:
        with engine.begin() as conn:
            conn.execute(text(f'DROP ROLE IF EXISTS "{role}"'))

    assert result.returncode != 0
    assert "拒绝" in result.stderr, result.stderr
    assert role in result.stderr, "必须说清是哪个角色"
    assert "超级用户" in result.stderr and "BYPASSRLS" in result.stderr
    assert "行级安全" in result.stderr
    # 拒绝发生在任何查询/写入之前，库没动
    assert "prt_draft" in _rows("prototype")
