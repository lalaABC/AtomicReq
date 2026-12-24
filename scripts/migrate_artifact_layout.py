#!/usr/bin/env python3
"""把历史产物搬到 data/ 布局：导出文件、原始资料相对路径、模型配置目录。

默认 dry-run：只读对照，输出「文件 ↔ export_job 记录」对照表与归不出清单，
不动任何文件、不写任何库。
--execute：先复制、sha256 校验一致、更新库、再删源；归不出的文件只列清单，
绝不删。目标库是应用主库时拒绝执行，除非显式加 --allow-primary-db（正式
迁移前请先 pg_dump 备份，回滚靠备份，不做双读兼容）。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

REPO_ROOT = Path(__file__).resolve().parents[1]
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def _ensure_api_path() -> None:
    """脚本从仓库根直接运行时，让 app.core.config 可导入（只读用）。"""
    api_dir = str(REPO_ROOT / "apps" / "api")
    if api_dir not in sys.path:
        sys.path.insert(0, api_dir)


def _app_settings():
    """应用配置统一口径：环境变量优先，其次 <仓库根>/apps/api/.env（不随 CWD 变）。

    pydantic-settings 对相对 env_file 只按 CWD 解析，从仓库根运行会读不到
    apps/api/.env，所以这里显式按仓库根定位；每次重新实例化 Settings，
    不复用 app.core.config 导入时创建的实例（它同样受 CWD 影响）。
    """
    _ensure_api_path()
    from app.core.config import Settings

    return Settings(_env_file=REPO_ROOT / "apps" / "api" / ".env")


def default_database_url() -> str:
    """生效配置（环境变量 / apps/api/.env 优先），与其它默认值同一口径。"""
    return str(_app_settings().DATABASE_URL)


def default_corpus_root() -> str:
    return str(_app_settings().CORPUS_ROOT)


def default_data_root() -> str:
    _ensure_api_path()
    from app.prototype import paths

    return str(paths.resolve_repo_dir(_app_settings().DATA_ROOT, paths.REPO_ROOT / "data"))


def default_ai_config_dir() -> str:
    _ensure_api_path()
    from app.prototype import paths

    return str(
        paths.resolve_api_dir(_app_settings().AI_CONFIG_DIR, Path(default_data_root()) / "ai")
    )


@dataclass
class Move:
    """一个文件的搬迁计划：库记录 ↔ 磁盘文件 ↔ 新位置。"""

    job_id: str
    project_id: str
    tenant_id: str
    source: Path
    target: Path
    new_relative: str
    note: str = ""


@dataclass
class Report:
    moves: list[Move] = field(default_factory=list)
    unmapped_jobs: list[tuple[str, str]] = field(default_factory=list)
    orphans: list[Path] = field(default_factory=list)
    path_updates: list[tuple[str, str, str]] = field(default_factory=list)
    unmapped_paths: list[tuple[str, str, str]] = field(default_factory=list)
    ai_plan: list[tuple[str, str]] = field(default_factory=list)
    ai_done: str = ""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def locate_file(raw_path: str, old_dirs: list[Path]) -> tuple[list[Path], str]:
    """库内 file_path ↔ 磁盘文件；唯一命中才可归位，其余进归不出清单。"""
    given = Path(raw_path).expanduser()
    if given.is_absolute() and given.is_file():
        return [given.resolve()], ""
    hits = sorted(
        {
            (directory / given.name).resolve()
            for directory in old_dirs
            if (directory / given.name).is_file()
        }
    )
    if not hits:
        return [], "文件缺失"
    if len(hits) == 1:
        return hits, ""
    digests = {sha256_of(hit) for hit in hits}
    if len(digests) == 1:
        return hits[:1], ""
    return hits, "多处同名且内容不同，无法唯一定位"


def _plan_export_row(row, old_dirs: list[Path], data_root: Path, report: Report) -> Path | None:
    """单个 export_job 的归位判断；可归位返回源文件，否则写进归不出清单。"""
    raw = row["file_path"]
    job_id = row["id"]
    project_id = row["project_id"]
    tenant_id = row["project_tenant"] or row["job_tenant"]
    if not raw:
        report.unmapped_jobs.append((job_id, "任务未产出文件（failed/queued）"))
        return None
    if not Path(str(raw)).is_absolute() and (data_root / str(raw)).is_file():
        # 已是数据根下的相对路径：幂等复跑时视为已迁移，不误报文件缺失。
        return None
    if not project_id:
        report.unmapped_jobs.append((job_id, "找不到所属项目"))
        return None
    if not SAFE_ID.fullmatch(str(project_id)) or not SAFE_ID.fullmatch(str(tenant_id)):
        report.unmapped_jobs.append((job_id, "项目/租户 id 不是安全目录名"))
        return None
    hits, note = locate_file(str(raw), old_dirs)
    if len(hits) != 1:
        report.unmapped_jobs.append((job_id, note or "定位到多个文件"))
        return None
    source = hits[0]
    target = (
        data_root
        / "tenants"
        / str(tenant_id)
        / "projects"
        / str(project_id)
        / "exports"
        / source.name
    )
    relative = target.relative_to(data_root).as_posix()
    report.moves.append(Move(job_id, str(project_id), str(tenant_id), source, target, relative))
    return source


def plan_exports(conn, old_dirs: list[Path], data_root: Path, report: Report) -> None:
    rows = conn.execute(
        text(
            "SELECT ej.id, ej.file_path, ej.tenant_id AS job_tenant,"
            " m.project_id AS project_id, m.tenant_id AS project_tenant"
            " FROM export_job ej"
            " LEFT JOIN document_version dv ON dv.id = ej.document_version_id"
            " LEFT JOIN document_manifest m ON m.id = dv.manifest_id"
            " ORDER BY ej.id"
        )
    ).mappings()
    used: set[Path] = set()
    for row in rows:
        source = _plan_export_row(row, old_dirs, data_root, report)
        if source is not None:
            used.add(source)
    for directory in old_dirs:
        if not directory.is_dir():
            continue
        for item in sorted(directory.iterdir()):
            if item.is_file() and item.resolve() not in used:
                report.orphans.append(item)


def apply_export_moves(conn, report: Report) -> list[Path]:
    """先复制、校验一致、更新库；删源放到提交后，库失败时文件已复制但不删源。"""
    copied: list[Move] = []
    for move in report.moves:
        move.target.parent.mkdir(parents=True, exist_ok=True)
        if move.target.exists():
            if sha256_of(move.source) != sha256_of(move.target):
                raise SystemExit(f"校验失败，目标已存在且内容不同：{move.target}")
            copied.append(move)
            continue
        shutil.copy2(move.source, move.target)
        if sha256_of(move.source) != sha256_of(move.target):
            move.target.unlink(missing_ok=True)
            raise SystemExit(f"sha256 校验不一致，已回滚本次复制：{move.target}")
        copied.append(move)
    for move in copied:
        conn.execute(
            text("UPDATE export_job SET file_path = :p WHERE id = :i"),
            {"p": move.new_relative, "i": move.job_id},
        )
    return [move.source for move in copied]


def plan_source_paths(conn, corpus_root: Path, report: Report) -> None:
    """绝对路径 → 相对 CORPUS_ROOT；不在语料根下的原样保留并列入清单。"""
    queries = [
        ("source_document", "SELECT id, path AS raw FROM source_document WHERE path LIKE '/%'"),
        (
            "source_blob",
            "SELECT id, first_seen_path AS raw FROM source_blob WHERE first_seen_path LIKE '/%'",
        ),
        ("project", "SELECT id, source_dir AS raw FROM project WHERE source_dir LIKE '/%'"),
    ]
    base = corpus_root.resolve()
    for table, sql in queries:
        for row in conn.execute(text(sql)).mappings():
            raw = Path(str(row["raw"]))
            try:
                relative = raw.resolve().relative_to(base).as_posix()
            except ValueError:
                report.unmapped_paths.append((table, str(row["id"]), str(raw)))
                continue
            report.path_updates.append((table, str(row["id"]), relative))


def apply_source_paths(conn, report: Report) -> None:
    for table, row_id, relative in report.path_updates:
        columns = {
            "source_document": "path",
            "source_blob": "first_seen_path",
            "project": "source_dir",
        }
        column = columns[table]
        conn.execute(
            text(f"UPDATE {table} SET {column} = :p WHERE id = :i"),
            {"p": relative, "i": row_id},
        )


AI_COPY = "待复制"
AI_COPIED = "已复制并校验"
AI_IN_PLACE = "已就位（目标同名文件一致）"
AI_CONFLICT = "冲突（目标同名文件内容不同）"


def _ai_plan(ai_src: Path, ai_dst: Path) -> list[tuple[str, str]]:
    plan: list[tuple[str, str]] = []
    for item in sorted(ai_src.rglob("*")):
        if not item.is_file():
            continue
        name = str(item.relative_to(ai_src))
        other = ai_dst / name
        if not other.exists():
            plan.append((name, AI_COPY))
        elif other.is_file() and sha256_of(item) == sha256_of(other):
            plan.append((name, AI_IN_PLACE))
        else:
            plan.append((name, AI_CONFLICT))
    return plan


def _ai_paths_overlap(ai_src: Path, ai_dst: Path) -> bool:
    """任一方是另一方的子目录时，搬迁会把目标随源目录一起删掉，必须拒绝。"""
    source = ai_src.resolve()
    target = ai_dst.resolve()
    return source in target.parents or target in source.parents


def plan_ai_files(ai_src: Path, ai_dst: Path, report: Report) -> None:
    """目标已存在时也逐文件给出结论；dry-run 与 execute 共用这份清单。"""
    if not ai_src.is_dir() or ai_src.resolve() == ai_dst.resolve():
        return
    report.ai_plan = _ai_plan(ai_src, ai_dst)


def _copy_ai_files(ai_src: Path, ai_dst: Path, plan: list[tuple[str, str]]) -> None:
    """复制缺失文件并整体复核；任何失败都回滚本次复制，源目录保持不动。"""
    copied: list[Path] = []
    try:
        for name, status in plan:
            if status == AI_IN_PLACE:
                continue
            source = ai_src / name
            target = ai_dst / name
            target.parent.mkdir(parents=True, exist_ok=True)
            # 先登记再复制：复制中途失败留下的半截文件也在回滚范围内。
            copied.append(target)
            shutil.copy2(source, target)
            if sha256_of(source) != sha256_of(target):
                raise SystemExit(f"AI 配置复制校验失败：{name}")
        # 删除源之前再整体核验一遍，防止目标在计划之后被改动。
        for name, _ in plan:
            if sha256_of(ai_src / name) != sha256_of(ai_dst / name):
                raise SystemExit(f"AI 配置最终校验失败：{name}")
    except BaseException:
        for target in copied:
            target.unlink(missing_ok=True)
        raise


def apply_ai_move(ai_src: Path, ai_dst: Path, report: Report) -> None:
    """逐文件复制并 sha256 校验，全部就位后才删源；不打印任何文件内容（含密钥）。"""
    if not ai_src.is_dir():
        return
    if ai_src.resolve() == ai_dst.resolve():
        report.ai_done = "源目录与目标目录相同，无需搬迁"
        return
    if ai_dst.exists() and not ai_dst.is_dir():
        raise SystemExit(f"AI 配置目标不是目录：{ai_dst}")
    plan = report.ai_plan or _ai_plan(ai_src, ai_dst)
    conflicts = [name for name, status in plan if status == AI_CONFLICT]
    if conflicts:
        report.ai_done = "目标目录存在同名但内容不同的文件，未做任何改动：" + "、".join(conflicts)
        raise SystemExit(report.ai_done)
    try:
        _copy_ai_files(ai_src, ai_dst, plan)
    except BaseException:
        report.ai_done = "AI 配置未动：复制失败，已回滚本次复制并保留源目录"
        raise
    copied_count = sum(1 for _, status in plan if status == AI_COPY)
    # 复制并校验通过后「已复制并校验」即成立，先写逐文件状态再删源：
    # 删源失败时汇总行与逐文件行说的是同一件事，人工核对不会被误导。
    report.ai_plan = [(name, AI_COPIED if status == AI_COPY else status) for name, status in plan]
    try:
        shutil.rmtree(ai_src)
    except OSError:
        report.ai_done = "AI 配置已复制并校验通过，但删除源目录失败，请人工核对"
        raise
    report.ai_done = (
        f"已复制 {copied_count} 个文件、{len(plan) - copied_count} 个文件原本已就位，"
        f"全部校验通过并删除源目录：{ai_src} → {ai_dst}"
    )


def guard_primary_db(db_url: str, allow: bool) -> None:
    """目标库名命中「生效配置」或「Settings 内置默认」任一都拒绝。

    只拦生效配置会漏：环境变量/.env 指向克隆库时（预览、测试环境），真实主库
    反而放行；只拦内置默认又会误伤克隆库自己。两个口径都拦才完整。
    """
    if allow:
        return
    target = make_url(db_url).database
    effective = make_url(default_database_url()).database
    if target == effective:
        raise SystemExit(
            f"拒绝：目标库 {target!r} 是当前生效配置的应用主库（环境变量 / apps/api/.env）。"
            "写库 + 搬文件需主人批准后加 --allow-primary-db。"
        )
    from app.core.config import Settings

    builtin = make_url(Settings.model_fields["DATABASE_URL"].default).database
    if target == builtin:
        raise SystemExit(
            f"拒绝：目标库 {target!r} 是应用内置默认主库。"
            "写库 + 搬文件需主人批准后加 --allow-primary-db。"
        )


def print_report(report: Report, execute: bool) -> None:
    lines: list[str] = []
    lines.append("## export_job ↔ 文件 对照（可归位）")
    for move in report.moves:
        lines.append(
            f"- {move.job_id} → 项目 {move.project_id}：{move.source.name} → {move.new_relative}"
        )
    lines.append(f"\n共 {len(report.moves)} 个任务可归位")
    lines.append("\n## 归不出（export_job 有记录但无法唯一定位文件）")
    for job_id, note in report.unmapped_jobs:
        lines.append(f"- {job_id}：{note}")
    lines.append("\n## 孤儿文件（磁盘有、库无记录，只列清单不处理）")
    for item in report.orphans:
        lines.append(f"- {item}")
    lines.append(f"\n共 {len(report.orphans)} 个孤儿文件")
    lines.append("\n## 原始资料路径转换（绝对 → 相对 CORPUS_ROOT）")
    for table, row_id, relative in report.path_updates:
        lines.append(f"- {table}.id={row_id} → {relative}")
    lines.append("\n## 原始资料路径无法转换（绝对路径不在语料根下，原样保留）")
    for table, row_id, raw in report.unmapped_paths:
        lines.append(f"- {table}.id={row_id}：{raw}")
    lines.append("\n## 模型配置目录")
    if report.ai_plan:
        for name, status in report.ai_plan:
            lines.append(f"  - {name}：{status}")
        conflicts = sum(1 for _, status in report.ai_plan if status == AI_CONFLICT)
        lines.append(f"  共 {len(report.ai_plan)} 个文件，其中冲突 {conflicts} 个")
    if report.ai_done:
        lines.append(f"- {report.ai_done}")
    lines.append(f"\n模式：{'--execute 正式迁移' if execute else 'dry-run 只读对照'}")
    text_body = "\n".join(lines)
    print(text_body)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--execute", action="store_true", help="正式执行（默认 dry-run 只读）")
    parser.add_argument(
        "--db-url",
        default=os.environ.get("DATABASE_URL", ""),
        help="数据库连接串（默认读 DATABASE_URL）",
    )
    parser.add_argument("--data-root", default=None, help="数据根（默认读应用配置 DATA_ROOT）")
    parser.add_argument("--corpus-root", default=None, help="语料根（默认读配置）")
    parser.add_argument(
        "--old-export-dir",
        action="append",
        default=None,
        help="历史导出目录，可多次；默认 apps/api/var/exports 与 var/exports",
    )
    parser.add_argument("--ai-src", default=str(REPO_ROOT / "apps" / "api" / "var" / "ai"))
    parser.add_argument(
        "--ai-dst", default=None, help="AI 配置目标目录（默认读应用配置 AI_CONFIG_DIR）"
    )
    parser.add_argument(
        "--allow-primary-db", action="store_true", help="确认允许对主库执行（主人批准后使用）"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    data_root = Path(args.data_root or default_data_root()).expanduser().resolve()
    old_dirs = (
        [Path(item).expanduser().resolve() for item in args.old_export_dir]
        if args.old_export_dir
        else [
            (REPO_ROOT / "apps" / "api" / "var" / "exports").resolve(),
            (REPO_ROOT / "var" / "exports").resolve(),
        ]
    )
    corpus_root = Path(args.corpus_root or default_corpus_root()).expanduser().resolve()
    ai_src = Path(args.ai_src).expanduser().resolve()
    ai_dst = Path(args.ai_dst or default_ai_config_dir()).expanduser().resolve()
    if _ai_paths_overlap(ai_src, ai_dst):
        raise SystemExit(
            f"拒绝：AI 配置源目录与目标目录互相包含，搬迁会删掉目标：{ai_src} ↔ {ai_dst}"
        )
    report = Report()
    # 冲突检查放在任何写库、搬文件之前，冲突时「未做任何改动」才成立。
    plan_ai_files(ai_src, ai_dst, report)

    db_url = args.db_url or default_database_url()
    engine: Engine = create_engine(db_url)
    if args.execute:
        guard_primary_db(db_url, args.allow_primary_db)
    with engine.connect() as conn:
        plan_exports(conn, old_dirs, data_root, report)
        plan_source_paths(conn, corpus_root, report)
        if args.execute:
            conflicts = [name for name, status in report.ai_plan if status == AI_CONFLICT]
            if conflicts:
                report.ai_done = "目标目录存在同名但内容不同的文件，未做任何改动：" + "、".join(
                    conflicts
                )
                print_report(report, args.execute)
                return 1
            moved = apply_export_moves(conn, report)
            apply_source_paths(conn, report)
            conn.commit()
            for source in dict.fromkeys(moved):
                source.unlink(missing_ok=True)
            print(f"已更新 {len(moved)} 个 export_job 记录并删除对应源文件")
            try:
                apply_ai_move(ai_src, ai_dst, report)
            except BaseException:
                # 导出已经落库并删了源文件，失败提示必须如实说明这一状态。
                report.ai_done = "导出归位已完成；" + (report.ai_done or "AI 配置未完成搬迁")
                print_report(report, args.execute)
                raise
    print_report(report, args.execute)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
