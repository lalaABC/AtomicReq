"""闭环审核快照的业务流程段（从 closure_review_scope.py 拆出）。

锁定版本只使用需求快照里的流程引用，不再读取可能已变化的流程资产正文；
未锁版时按项目流程配置与需求引用取并集解析流程与节点。
"""

from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, col, select

from app.models import (
    BusinessProcess,
    BusinessProcessStep,
    BusinessProcessVersion,
    ProjectProcessConfig,
)


def _text(value: Any) -> Any:
    """保留完整文本，只去掉首尾空白；空串归一为 None。"""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _value(value: Any) -> Any:
    """完整 JSON 化，不按深度/长度截断；字典键排序保证 hash 稳定。"""
    if isinstance(value, dict):
        return {
            str(key): _value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_value(item) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _list(values: Any) -> list[Any]:
    if not isinstance(values, list):
        return []
    result: list[Any] = []
    for value in values:
        cleaned = _value(value)
        if cleaned is None:
            continue
        result.append(cleaned)
    return result


def _dedupe(values: list[Any]) -> list[Any]:
    result: list[Any] = []
    seen: set[str] = set()
    for value in values:
        key = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _process_keys(refs: list[Any]) -> list[str]:
    keys: list[str] = []
    for ref in refs:
        if isinstance(ref, dict):
            for key in ("process_id", "id", "process_code", "code"):
                value = ref.get(key)
                if isinstance(value, str) and value.strip():
                    keys.append(value.strip())
        elif isinstance(ref, str) and ref.strip():
            keys.append(ref.strip())
    return list(dict.fromkeys(keys))


def _resolve_process(session: Session, tenant_id: str, key: str) -> BusinessProcess | None:
    process = session.get(BusinessProcess, key)
    if process is not None and process.tenant_id != tenant_id:
        process = None
    if process is None:
        process = session.exec(
            select(BusinessProcess).where(
                BusinessProcess.tenant_id == tenant_id,
                BusinessProcess.code == key,
            )
        ).first()
    return process


def _process_steps(session: Session, version_id: str) -> list[dict[str, Any]]:
    rows = session.exec(
        select(BusinessProcessStep)
        .where(BusinessProcessStep.process_version_id == version_id)
        .order_by(col(BusinessProcessStep.seq))
    ).all()
    return [
        {
            "seq": step.seq,
            "step_key": step.step_key,
            "step_type": step.step_type,
            "role": step.role,
            "terminal": step.terminal,
            "condition": _text(step.condition),
            "rule_refs": _list(step.rule_refs),
            "inputs": _value(step.inputs),
            "outputs": _value(step.outputs),
            "optional": step.optional,
            "next_step_key": step.next_step_key,
            "reject_branch": _text(step.reject_branch),
        }
        for step in rows
    ]


def _frozen_process_payloads(requirement_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """锁定版本只使用快照里的引用，不再读取可能已变化的流程资产正文。"""
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in requirement_rows:
        for ref in row.get("process_refs") or []:
            if isinstance(ref, dict):
                process_id = _text(ref.get("process_id") or ref.get("id"))
                code = _text(ref.get("code"))
                name = _text(ref.get("name"))
                key = process_id or code or name
                if not key or key in seen:
                    continue
                seen.add(key)
                result.append(
                    {
                        "id": process_id,
                        "code": code,
                        "name": name,
                        "version": _text(ref.get("version") or ref.get("semver")),
                        "description": None,
                        "sla_policy": None,
                        "enabled": True,
                        "params": {},
                        "note": None,
                        "step_count": ref.get("step_count"),
                        "steps": [],
                    }
                )
            elif isinstance(ref, str) and ref.strip() and ref.strip() not in seen:
                seen.add(ref.strip())
                result.append(
                    {
                        "id": None,
                        "code": None,
                        "name": ref.strip(),
                        "version": None,
                        "description": None,
                        "sla_policy": None,
                        "enabled": True,
                        "params": {},
                        "note": None,
                        "step_count": None,
                        "steps": [],
                    }
                )
    return result


def project_process_payloads(
    session: Session,
    tenant_id: str,
    project_id: str,
    requirement_rows: list[dict[str, Any]],
    *,
    allow_asset_lookup: bool,
) -> list[dict[str, Any]]:
    if not allow_asset_lookup:
        return _frozen_process_payloads(requirement_rows)
    configs = session.exec(
        select(ProjectProcessConfig, BusinessProcess)
        .join(BusinessProcess, col(BusinessProcess.id) == col(ProjectProcessConfig.process_id))
        .where(
            ProjectProcessConfig.tenant_id == tenant_id,
            ProjectProcessConfig.project_id == project_id,
            BusinessProcess.tenant_id == tenant_id,
        )
        .order_by(BusinessProcess.code)
    ).all()
    config_by_id = {config.process_id: config for config, _process in configs}
    referenced_ids: set[str] = set()
    targets: dict[str, tuple[BusinessProcess, ProjectProcessConfig | None]] = {}
    for key in _process_keys(
        [ref for row in requirement_rows for ref in row.get("process_refs") or []]
    ):
        process = _resolve_process(session, tenant_id, key)
        if process is None:
            continue
        referenced_ids.add(process.id)
        targets.setdefault(process.id, (process, config_by_id.get(process.id)))
    for config, process in configs:
        if config.enabled or process.id in referenced_ids:
            targets[process.id] = (process, config)

    return [
        _process_payload(session, tenant_id, process, config)
        for process, config in sorted(targets.values(), key=lambda pair: pair[0].code)
    ]


def _process_payload(
    session: Session,
    tenant_id: str,
    process: BusinessProcess,
    config: ProjectProcessConfig | None,
) -> dict[str, Any]:
    version = _configured_process_version(session, tenant_id, process, config)
    return {
        "id": process.id,
        "code": process.code,
        "name": process.name,
        "scope": process.scope,
        "version": version.semver if version is not None else None,
        "description": _text(
            (version.description if version is not None else None) or process.description
        ),
        "sla_policy": _text(version.sla_policy if version is not None else None),
        "enabled": bool(config.enabled) if config is not None else True,
        "params": _value(config.params or {}) if config is not None else {},
        "note": _text(config.note) if config is not None else None,
        "steps": _process_steps(session, version.id) if version is not None else [],
    }


def _configured_process_version(
    session: Session,
    tenant_id: str,
    process: BusinessProcess,
    config: ProjectProcessConfig | None,
) -> BusinessProcessVersion | None:
    version = None
    if config is not None and config.process_version_id:
        version = session.get(BusinessProcessVersion, config.process_version_id)
    if version is not None and (version.tenant_id != tenant_id or version.process_id != process.id):
        version = None
    if version is None and process.current_version_id:
        version = session.get(BusinessProcessVersion, process.current_version_id)
        if version is not None and (
            version.tenant_id != tenant_id or version.process_id != process.id
        ):
            version = None
    return version
