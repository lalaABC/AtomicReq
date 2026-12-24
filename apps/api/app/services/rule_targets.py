"""业务规则绑定目标的解析与校验：target_type → 模型类的纯映射。"""

from __future__ import annotations

from sqlmodel import Session

from app import models as models_pkg
from app.core.errors import bad_request, not_found
from app.models import (
    Atom,
    AtomFamily,
    BusinessProcess,
    CapabilityTemplate,
    CompositionTemplate,
    Project,
)

# target_type → 绑定目标的模型类；industry_solution 需兼容旧库，单独校验。
_TARGET_MODELS = {
    "capability_template": CapabilityTemplate,
    "atom": Atom,
    "module": AtomFamily,
    "process": BusinessProcess,
    "project": Project,
}


def _validate_industry_target(session: Session, tenant_id: str, target_id: str) -> None:
    industry_solution_cls = getattr(models_pkg, "IndustrySolution", None)
    if industry_solution_cls is not None:
        row = session.get(industry_solution_cls, target_id)
        if row is None or row.tenant_id != tenant_id:
            raise not_found("industry_solution", target_id)
        return
    row = session.get(CompositionTemplate, target_id)
    if row is not None and row.tenant_id != tenant_id:
        raise not_found("industry_solution", target_id)


def _validate_target(session: Session, tenant_id: str, target_type: str, target_id: str) -> None:
    if target_type == "industry_solution":
        _validate_industry_target(session, tenant_id, target_id)
        return
    model = _TARGET_MODELS.get(target_type)
    if model is None:
        raise bad_request("INVALID_TARGET_TYPE", f"Unsupported target: {target_type}")
    row = session.get(model, target_id)
    if row is None or row.tenant_id != tenant_id:
        raise not_found(target_type, target_id)
