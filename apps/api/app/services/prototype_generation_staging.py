"""生成产物落盘前的目录基线拷贝、安全校验与原子替换（staging → 正式产物）。"""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.models import Prototype
from app.prototype import components_guard, html_guard, paths
from app.prototype.core import project_config
from app.prototype.core.endpoints import pages_outside_endpoints
from app.services.prototype_skeleton_seed import (
    render_skeleton_page_html,
    seed_staging_placeholders,
)

__all__ = [
    "ArtifactValidationError",
    "StagingContext",
    "prepare_staging_dir",
    "render_skeleton_page_html",
    "replace_generation_files",
    "seed_staging_placeholders",
    "snapshot_locked_hashes",
    "validate_locked_integrity",
    "validate_page_file",
    "validate_page_scope",
    "validate_staging_artifacts",
]

_GENERATION_FILES = (
    project_config.CONFIG_NAME,
    "pages",
    html_guard.THEME_META_NAME,
    components_guard.COMPONENTS_META_NAME,
)


class ArtifactValidationError(Exception):
    """生成产物未通过服务端范围、锁页或内容安全校验。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class StagingContext:
    stage_dir: Path
    locked_hashes: dict[str, tuple[str, str]]
    baseline_ids: set[str]


def validate_staging_artifacts(
    prototype: Prototype,
    stage: StagingContext | Path,
    approved_pages: list[str],
    approved_endpoints: list[str],
    locked_page_ids: set[str],
    *,
    allow_partial_missing: bool = False,
) -> list[dict[str, Any]]:
    """校验 staging 中路由、锁页物理完整性与单页 HTML 安全性。"""
    approved = [str(item) for item in approved_pages if str(item).strip()]
    if not approved:
        raise ArtifactValidationError("PROTOTYPE_SCOPE_REQUIRED", "生成 run 没有已批准的页面范围")
    if isinstance(stage, StagingContext):
        stage_dir, locked_hashes, baseline_ids = (
            stage.stage_dir,
            stage.locked_hashes,
            stage.baseline_ids,
        )
    else:
        stage_dir, locked_hashes, baseline_ids = stage, {}, set()

    config = project_config.parse_config_js(stage_dir / project_config.CONFIG_NAME)
    pages = [
        page
        for _mod, _mtype, page in project_config.iter_pages(config)
        if isinstance(page, dict) and page.get("id")
    ]
    validate_page_scope(
        prototype,
        pages,
        approved,
        approved_endpoints,
        locked_page_ids,
        baseline_ids=baseline_ids,
        allow_partial_missing=allow_partial_missing,
    )
    validate_locked_integrity(stage_dir, locked_hashes)
    approved_set = set(approved)
    for page in pages:
        validate_page_file(stage_dir, page, strict_guard=str(page.get("id")) in approved_set)
    return [
        {
            "id": str(page.get("id")),
            "name": page.get("name") or page.get("title"),
            "path": project_config.page_filename(page),
        }
        for page in pages
    ]


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _route_map(root: Path) -> dict[str, dict[str, Any]]:
    config = project_config.parse_config_js(root / project_config.CONFIG_NAME)
    result: dict[str, dict[str, Any]] = {}
    for _mod, _mtype, page in project_config.iter_pages(config):
        pid = str(page.get("id") or "").strip()
        if pid:
            result[pid] = page
    return result


def snapshot_locked_hashes(root: Path, locked_page_ids: set[str]) -> dict[str, tuple[str, str]]:
    """记录已有产物中各锁定页面的 (相对路径, SHA-256)，用于提升前物理防篡改核验。"""
    if not locked_page_ids:
        return {}
    routes = _route_map(root)
    snapshots: dict[str, tuple[str, str]] = {}
    pages_root = (root / "pages").resolve()
    for pid in sorted(locked_page_ids):
        page = routes.get(pid)
        if not page:
            continue
        rel = project_config.page_filename(page)
        if not rel:
            continue
        target = (root / "pages" / rel).resolve()
        if target.is_relative_to(pages_root) and target.is_file():
            snapshots[pid] = (rel, _file_sha256(target))
    return snapshots


def prepare_staging_dir(
    base: Path, run_id: str, locked_page_ids: set[str]
) -> tuple[Path, dict[str, tuple[str, str]], set[str]]:
    """把既有正式目录基线复制到 `.staging/<run_id>`，保证单页补画与跳锁刷新不丢既有页。"""
    stage = base / paths.STAGING_DIR_NAME / run_id
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    for name in _GENERATION_FILES:
        src = base / name
        dst = stage / name
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.is_file():
            shutil.copy2(src, dst)
    baseline_ids = set(_route_map(base).keys())
    locked_hashes = snapshot_locked_hashes(base, locked_page_ids)
    return stage, locked_hashes, baseline_ids


def validate_locked_integrity(stage: Path, locked_hashes: dict[str, tuple[str, str]]) -> None:
    """物理核验已锁定页面的文件在 staging 中未被改动或删除。"""
    if not locked_hashes:
        return
    tampered: list[str] = []
    pages_root = (stage / "pages").resolve()
    for pid, (rel, expected_hash) in locked_hashes.items():
        candidate = (stage / "pages" / rel).resolve()
        if (
            not candidate.is_relative_to(pages_root)
            or not candidate.is_file()
            or _file_sha256(candidate) != expected_hash
        ):
            tampered.append(pid)
    if tampered:
        raise ArtifactValidationError(
            "PROTOTYPE_PAGE_LOCKED",
            f"检测到已加人工精修锁的页面被修改或删除，已拒绝发布（{', '.join(tampered)}）",
        )


def validate_page_scope(
    prototype: Prototype,
    pages: list[dict[str, Any]],
    approved: list[str],
    approved_endpoints: list[str],
    locked_page_ids: set[str],
    *,
    baseline_ids: set[str] | None = None,
    allow_partial_missing: bool = False,
) -> list[str]:
    """校验生成后的路由集合满足批准范围、端点边界与人工精修锁约束。"""
    if not pages:
        raise ArtifactValidationError(
            "PROTOTYPE_EMPTY_ARTIFACT",
            "生成结束但没有写入任何页面，请检查模型输出或重试",
        )
    route_ids = [str(page.get("id")) for page in pages]
    duplicates = sorted({pid for pid in route_ids if route_ids.count(pid) > 1})
    if duplicates:
        raise ArtifactValidationError(
            "PROTOTYPE_DUPLICATE_PAGE", f"生成结果页面 id 重复：{', '.join(duplicates[:8])}"
        )

    approved_set = set(approved)
    baseline = baseline_ids or set()
    blocked_locked = sorted(approved_set & locked_page_ids)
    if blocked_locked:
        raise ArtifactValidationError(
            "PROTOTYPE_PAGE_LOCKED",
            f"页面已启用人工精修锁，请先解锁再重绘（{', '.join(blocked_locked)}）",
        )

    missing = [] if allow_partial_missing else sorted(approved_set - set(route_ids))
    extra = sorted(set(route_ids) - approved_set - baseline)
    if allow_partial_missing and not (approved_set & set(route_ids)):
        raise ArtifactValidationError(
            "PROTOTYPE_EMPTY_ARTIFACT",
            "本次生成未能产出任何已批准页面，已保留原有正式版本",
        )
    if missing or extra:
        detail = [f"缺少：{', '.join(missing[:8])}"] if missing else []
        if extra:
            detail.append(f"越界：{', '.join(extra[:8])}")
        raise ArtifactValidationError(
            "PROTOTYPE_SCOPE_MISMATCH", f"生成页面与批准范围不一致（{'；'.join(detail)}）"
        )

    if approved_endpoints:
        target_pages = [p for p in pages if str(p.get("id")) in approved_set]
        offenders = pages_outside_endpoints(target_pages, approved_endpoints)
        if offenders:
            raise ArtifactValidationError(
                "PROTOTYPE_ENDPOINT_MISMATCH",
                f"生成页面不属于已批准业务端：{', '.join(offenders[:8])}",
            )
    return route_ids


def validate_page_file(stage: Path, page: dict[str, Any], *, strict_guard: bool = True) -> None:
    """校验单页 HTML 文件存在、未越界，且通过安全与标注注入复验。"""
    filename = project_config.page_filename(page)
    pid = str(page.get("id"))
    if not filename:
        raise ArtifactValidationError("PROTOTYPE_PAGE_MISSING", f"页面 {pid} 缺少文件路径")
    target = (stage / "pages" / filename).resolve()
    pages_root = (stage / "pages").resolve()
    if not target.is_relative_to(pages_root):
        raise ArtifactValidationError("PROTOTYPE_PAGE_PATH_INVALID", f"页面 {pid} 路径越界")
    if not target.is_file():
        raise ArtifactValidationError(
            "PROTOTYPE_PAGE_MISSING", f"页面 {pid} 文件不存在：{filename}"
        )
    try:
        content = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise ArtifactValidationError("PROTOTYPE_PAGE_UNREADABLE", f"页面 {pid} 无法读取") from exc
    if not content.strip() or "<html" not in content.lower():
        raise ArtifactValidationError("PROTOTYPE_PAGE_EMPTY", f"页面 {pid} 内容为空或不是 HTML")
    if strict_guard:
        if 'data-proto-skeleton="1"' in content:
            raise ArtifactValidationError(
                "PROTOTYPE_PAGE_INCOMPLETE",
                f"页面 {pid} 仍为占位骨架屏，未能完成绘制，已保留原有正式版本",
            )
        try:
            html_guard.validate_stored_page_html(content, page_id=pid)
        except html_guard.HtmlValidationError as exc:
            raise ArtifactValidationError(exc.code, exc.message) from exc


def _move_current_to_backup(base: Path, backup: Path, moved: list[tuple[Path, Path]]) -> None:
    for name in _GENERATION_FILES:
        current = base / name
        if current.exists():
            target = backup / name
            shutil.move(str(current), str(target))
            moved.append((current, target))


def _install_staged_files(base: Path, stage: Path, installed: list[Path]) -> None:
    for name in _GENERATION_FILES:
        source = stage / name
        if source.exists():
            target = base / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
            installed.append(target)


def _restore_generation_files(
    moved: list[tuple[Path, Path]], installed: list[Path], stage: Path
) -> None:
    for target in installed:
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
    for current, target in moved:
        if target.exists():
            shutil.move(str(target), str(current))
    shutil.rmtree(stage, ignore_errors=True)


def replace_generation_files(base: Path, stage: Path, run_id: str) -> None:
    """原子替换 config.js、pages 与主题元信息；任一步失败立即回滚。"""
    backup = base / paths.STAGING_DIR_NAME / f"{run_id}.backup"
    if backup.exists():
        shutil.rmtree(backup)
    backup.mkdir(parents=True, exist_ok=True)
    moved: list[tuple[Path, Path]] = []
    installed: list[Path] = []
    try:
        _move_current_to_backup(base, backup, moved)
        _install_staged_files(base, stage, installed)
        shutil.rmtree(backup, ignore_errors=True)
        shutil.rmtree(stage, ignore_errors=True)
    except Exception:
        _restore_generation_files(moved, installed, stage)
        raise
