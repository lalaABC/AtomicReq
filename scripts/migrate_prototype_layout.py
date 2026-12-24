#!/usr/bin/env python3
"""把历史原型目录搬到 data/ 布局，并删掉库里没有项目的原型草稿。

默认 dry-run：只读对照，输出「磁盘原型目录 ↔ 库里原型记录」对照表、孤儿目录、
待删除的无项目草稿，以及 alembic 给 prototype.project_id 加 NOT NULL 的前置条件，
不动任何文件、不写任何库。
--execute：先复制、sha256 校验一致、提交库（删草稿及其运行/标注）、再删源；
对不上的文件一律不删，进报告。孤儿目录只列清单。
目标库是应用主库时拒绝执行，除非显式加 --allow-primary-db（正式迁移前请先
pg_dump 备份，回滚靠备份，不做双读兼容）。
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from migrate_artifact_layout import (  # noqa: E402
    default_data_root,
    default_database_url,
    guard_primary_db,
    sha256_of,
)

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
# 库里 prototype 只存索引与状态，没有路径列：原型不写路径，export_job 才写。
DB_PATH_COLUMNS = "prototype 表没有路径列，归位后无需更新库记录"
# 脚本读写的三张原型表；它们开着行级安全时，绕不过的角色会静默漏行
RLS_TABLES = ("prototype", "prototype_annotation", "prototype_run")


@dataclass
class Move:
    """一个原型目录的搬迁计划：库记录 ↔ 旧目录 ↔ 新目录。"""

    prototype_id: str
    tenant_id: str
    project_id: str
    name: str
    source: Path
    target: Path
    files: int


@dataclass
class Draft:
    """库里没有项目的原型草稿：--execute 时连同它的运行、标注一并删除。"""

    prototype_id: str
    tenant_id: str
    name: str
    runs: int
    annotations: int
    disk_dir: Path | None


@dataclass
class Report:
    moves: list[Move] = field(default_factory=list)
    in_place: list[Move] = field(default_factory=list)
    unmapped: list[tuple[str, str]] = field(default_factory=list)
    orphans: list[Path] = field(default_factory=list)
    drafts: list[Draft] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)
    deleted_sources: int = 0
    drafts_deleted: int = 0


def _count(conn, table: str, prototype_id: str) -> int:
    return int(
        conn.execute(
            text(f"SELECT count(*) FROM {table} WHERE prototype_id = :i"),
            {"i": prototype_id},
        ).scalar_one()
    )


def _files_under(root: Path) -> list[Path]:
    return sorted(item for item in root.rglob("*") if not item.is_dir())


def compare_trees(source: Path, target: Path) -> tuple[str, str]:
    """目标不存在 → new；逐文件一致 → same；否则 conflict 并说明哪里对不上。"""
    if not target.exists():
        return "new", ""
    for src in _files_under(source):
        rel = src.relative_to(source)
        dst = target / rel
        if not dst.is_file():
            return "conflict", f"目标已存在但缺少文件：{rel}"
        if sha256_of(src) != sha256_of(dst):
            return "conflict", f"同名文件内容不同：{rel}"
    for dst in _files_under(target):
        if not (source / dst.relative_to(target)).is_file():
            return "conflict", f"目标多出源里没有的文件：{dst.relative_to(target)}"
    return "same", ""


def _plan_row(conn, row, old_root: Path, data_root: Path, report: Report) -> Path | None:
    """单条库记录的归位判断；返回它在旧根下的目录（存在时），供孤儿判定排除。"""
    prototype_id = str(row["id"])
    tenant_id = str(row["tenant_id"])
    project_id = str(row["project_id"] or "")
    source = old_root / tenant_id / prototype_id
    found = source if source.is_dir() else None
    if not project_id:
        report.drafts.append(
            Draft(
                prototype_id,
                tenant_id,
                str(row["name"]),
                _count(conn, "prototype_run", prototype_id),
                _count(conn, "prototype_annotation", prototype_id),
                found,
            )
        )
        # 草稿会被删，它的磁盘目录随之成孤儿：不进 known，让它出现在孤儿清单里
        return None
    if not row["project_ok"]:
        report.unmapped.append((prototype_id, "找不到所属项目"))
        return found
    if not all(SAFE_ID.fullmatch(x) for x in (tenant_id, project_id, prototype_id)):
        report.unmapped.append((prototype_id, "租户/项目/原型 id 不是安全目录名"))
        return found
    target = (
        data_root / "tenants" / tenant_id / "projects" / project_id / "prototypes" / prototype_id
    )
    if found is None:
        if target.is_dir():
            report.in_place.append(
                Move(prototype_id, tenant_id, project_id, str(row["name"]), source, target, 0)
            )
        else:
            report.unmapped.append((prototype_id, "源目录缺失"))
        return None
    state, note = compare_trees(source, target)
    if state == "conflict":
        report.unmapped.append((prototype_id, note))
        return found
    move = Move(
        prototype_id,
        tenant_id,
        project_id,
        str(row["name"]),
        source,
        target,
        len(_files_under(source)),
    )
    (report.in_place if state == "same" else report.moves).append(move)
    return found


def _plan_orphans(old_root: Path, known: set[Path], report: Report) -> None:
    if not old_root.is_dir():
        return
    for tenant_dir in sorted(old_root.iterdir()):
        if tenant_dir.is_dir():
            report.orphans.extend(
                item for item in sorted(tenant_dir.iterdir()) if item.is_dir() and item not in known
            )


def plan(conn, old_root: Path, data_root: Path, report: Report) -> None:
    rows = conn.execute(
        text(
            "SELECT p.id, p.tenant_id, p.project_id, p.name, t.id AS project_ok"
            " FROM prototype p"
            " LEFT JOIN project t ON t.id = p.project_id AND t.tenant_id = p.tenant_id"
            " ORDER BY p.tenant_id, p.id"
        )
    ).mappings()
    known = {found for row in rows if (found := _plan_row(conn, row, old_root, data_root, report))}
    _plan_orphans(old_root, known, report)


def _tmp_target(target: Path) -> Path:
    """正式目录旁的临时目录：复制完成、整棵校验一致后才原子改名到正式位置。

    名字带前导点和点号，不可能是合法原型 id（SAFE_ID 不含“.”），应用按
    「租户/项目/原型 id」寻址，不会把它当成一个原型目录。
    """
    return target.with_name(f".{target.name}.migrating")


def _copy_file(src: Path, dst: Path) -> str:
    """复制单个文件并校验；成功返回空串，否则返回原因。"""
    if not src.is_file():
        return f"源目录含非常规文件：{src.name}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return "" if sha256_of(src) == sha256_of(dst) else f"复制后校验不一致：{src.name}"


def _verify_tree(source: Path, target: Path) -> str:
    """整棵再核验一遍，防止复制/计划之后目标被改动。"""
    for src in _files_under(source):
        dst = target / src.relative_to(source)
        if not dst.is_file() or sha256_of(src) != sha256_of(dst):
            return "最终校验失败"
    return ""


def copy_tree_verified(move: Move) -> str:
    """先复制到正式目录旁的临时目录、整棵 sha256 校验一致，再原子改名到正式位置。

    失败或被强杀只留下临时目录（重跑先清掉它），正式目录要么不存在、要么完整，
    保证复跑幂等、不会把半截目标判成冲突卡住。
    """
    tmp = _tmp_target(move.target)
    shutil.rmtree(tmp, ignore_errors=True)  # 清掉上次被强杀可能留下的半截临时目录
    try:
        tmp.mkdir(parents=True)  # 空源目录也要建出临时目录，rename 才有着落
        for src in sorted(move.source.rglob("*")):
            if src.is_dir():
                (tmp / src.relative_to(move.source)).mkdir(parents=True, exist_ok=True)
                continue
            reason = _copy_file(src, tmp / src.relative_to(move.source))
            if reason:
                break
        else:
            reason = _verify_tree(move.source, tmp)
        if not reason:
            if move.target.exists():
                # 正常流程里走到这里的目标都是「new」，已存在说明计划后被外部改动
                reason = "目标已存在，疑似计划后被外部改动，目标与源均未动"
            else:
                tmp.replace(move.target)  # 同一文件系统内原子改名到正式目录
    except OSError as exc:
        reason = f"复制失败：{exc}"
    if reason:
        shutil.rmtree(tmp, ignore_errors=True)
    return reason


def check_role_can_bypass_rls(conn) -> None:
    """连接角色绕不过行级安全、而三张表又开了 RLS 时，查询和删除会被静默过滤成 0 行。

    预演会因此显示「0 可归位」却误报前置条件满足，正式执行还会漏删别的租户的草稿，
    所以直接拒绝。superuser 与带 BYPASSRLS 的角色都能绕过（FORCE RLS 只拦表 owner，
    不拦这两类）；表没开 RLS 时也不存在过滤，照常放行。
    """
    role = str(conn.execute(text("SELECT current_user")).scalar_one())
    row = conn.execute(
        text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
    ).one_or_none()
    if row is not None and (row.rolsuper or row.rolbypassrls):
        return
    enabled = [
        str(name)
        for name in conn.execute(
            text(
                "SELECT relname FROM pg_class"
                " WHERE relkind = 'r' AND relrowsecurity AND relname = ANY(:names)"
                " ORDER BY relname"
            ),
            {"names": list(RLS_TABLES)},
        ).scalars()
    ]
    if not enabled:
        return
    raise SystemExit(
        f"拒绝：当前数据库角色 {role!r} 不是超级用户、也没有 BYPASSRLS 权限，"
        f"但 {', '.join(enabled)} 开着行级安全，查询和删除会被静默过滤成 0 行，"
        "预演会误报「可归位 0 个、前置条件满足」。"
        "请改用超级用户角色连接（或给该角色授予 BYPASSRLS），或先临时关闭这些表的行级安全。"
    )


def delete_drafts(conn, report: Report) -> int:
    """按依赖顺序删：先标注与运行，再删草稿本身（外键挡住时整体回滚）。"""
    for draft in report.drafts:
        params = {"i": draft.prototype_id}
        conn.execute(text("DELETE FROM prototype_annotation WHERE prototype_id = :i"), params)
        conn.execute(text("DELETE FROM prototype_run WHERE prototype_id = :i"), params)
        conn.execute(text("DELETE FROM prototype WHERE id = :i AND project_id IS NULL"), params)
    return len(report.drafts)


def delete_sources(report: Report) -> None:
    """只删已复制并校验通过的源目录；删不掉的如实进报告。

    moves 在复制时已整棵校验过；in_place 的目标只在计划阶段比对过，
    删源前再复检一次，口径一致，防止计划到删除之间目标被改动。
    """

    def remove(move: Move) -> None:
        if not move.source.is_dir():
            return
        try:
            shutil.rmtree(move.source)
            report.deleted_sources += 1
        except OSError as exc:
            report.failed.append(
                (move.prototype_id, f"已复制并校验通过，但删除源目录失败，请人工核对（{exc}）")
            )

    for move in report.in_place:
        if move.source.is_dir() and _verify_tree(move.source, move.target):
            report.failed.append((move.prototype_id, "删前复检不通过，源目录未动"))
            continue
        remove(move)
    for move in report.moves:
        remove(move)
    for tenant_dir in sorted({move.source.parent for move in [*report.moves, *report.in_place]}):
        try:
            tenant_dir.rmdir()  # 只在搬空时成功，残留孤儿目录的租户目录原样保留
        except OSError:
            pass


def print_report(report: Report, execute: bool) -> None:
    lines = ["## 原型目录 ↔ 库里记录（可归位）"]
    for move in report.moves:
        lines.append(
            f"- {move.prototype_id}（租户 {move.tenant_id} / 项目 {move.project_id}"
            f" / {move.name}）：{move.source} → {move.target}（{move.files} 个文件）"
        )
    lines.append(f"\n共 {len(report.moves)} 个原型目录可归位")
    lines.append("\n## 已就位（目标已存在且内容一致，--execute 时只删源）")
    for move in report.in_place:
        lines.append(f"- {move.prototype_id}：{move.target}")
    lines.append(f"\n共 {len(report.in_place)} 个")
    lines.append("\n## 归不出（库有记录但磁盘对不上，不动）")
    for prototype_id, note in report.unmapped:
        lines.append(f"- {prototype_id}：{note}")
    lines.append("\n## 孤儿目录（磁盘有、库无记录，只列清单不处理）")
    for item in report.orphans:
        lines.append(f"- {item}")
    lines.append(f"\n共 {len(report.orphans)} 个孤儿目录")
    lines.append("\n## 无项目草稿（--execute 时连同其运行、标注一并删除）")
    for draft in report.drafts:
        disk = f"，磁盘目录 {draft.disk_dir}（删记录后成孤儿，只列清单）" if draft.disk_dir else ""
        lines.append(
            f"- {draft.prototype_id}（租户 {draft.tenant_id} / {draft.name}）："
            f"运行 {draft.runs} 条、标注 {draft.annotations} 条{disk}"
        )
    lines.append(
        f"\n已删除 {report.drafts_deleted} 条无项目草稿及其运行、标注"
        if report.drafts_deleted
        else f"\n共 {len(report.drafts)} 条无项目草稿"
    )
    if report.failed:
        lines.append("\n## 执行时的问题")
        for prototype_id, note in report.failed:
            lines.append(f"- {prototype_id}：{note}")
    lines.append(f"\n- {DB_PATH_COLUMNS}")
    # 执行后草稿已删，前置条件以库里的现状为准
    remaining = 0 if report.drafts_deleted else len(report.drafts)
    precondition = "满足" if not remaining else f"不满足（还有 {remaining} 条 project_id 为空）"
    lines.append(f"- alembic 加 NOT NULL 的前置条件：{precondition}")
    lines.append(f"\n模式：{'--execute 正式迁移' if execute else 'dry-run 只读对照'}")
    print("\n".join(lines))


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
    parser.add_argument(
        "--old-root",
        default=str(REPO_ROOT / "apps" / "api" / "var" / "prototypes"),
        help="历史原型根目录（旧布局 <租户>/<原型>）",
    )
    parser.add_argument(
        "--allow-primary-db", action="store_true", help="确认允许对主库执行（主人批准后使用）"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    data_root = Path(args.data_root or default_data_root()).expanduser().resolve()
    old_root = Path(args.old_root).expanduser().resolve()
    if old_root in data_root.parents or data_root in old_root.parents:
        raise SystemExit(
            f"拒绝：旧原型根与数据根互相包含，搬迁会删掉目标：{old_root} ↔ {data_root}"
        )
    db_url = args.db_url or default_database_url()
    if args.execute:
        guard_primary_db(db_url, args.allow_primary_db)
    report = Report()
    engine: Engine = create_engine(db_url)
    with engine.connect() as conn:
        check_role_can_bypass_rls(conn)
        plan(conn, old_root, data_root, report)
        if args.execute:
            verified = []
            for move in report.moves:
                reason = copy_tree_verified(move)
                if reason:
                    report.failed.append((move.prototype_id, f"{reason}；源目录未动"))
                else:
                    verified.append(move)
            # 库提交放在删源之前：库失败时文件已复制但不删源，复跑幂等
            report.drafts_deleted = delete_drafts(conn, report)
            conn.commit()
            # 复制失败的目录不进删源名单
            failed_ids = {pid for pid, _ in report.failed}
            report.moves = [m for m in verified if m.prototype_id not in failed_ids]
            delete_sources(report)
    print_report(report, args.execute)
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
