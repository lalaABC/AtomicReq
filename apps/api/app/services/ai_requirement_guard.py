"""需求装配提交的硬规则复核：与 Node 提交闸门同一套规则，外加查库核对。

阈值与词表都读 guard_rules（与注入提示词、Node 侧同一份配置）。
Node 侧先把原因回传模型重写；这里是落库前的权威复核，违反即报错，不静默纠正。
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.models import AgentAssemblyRun, Atom, IndustrySolution, ModuleVariant
from app.services import guard_rules
from app.services.ai_requirement_chat_features import _resolve_requirement_target

FEATURE_LAYERS = ("frontend", "backend", "both")
FEATURE_ORIGINS = ("reuse", "variant", "greenfield")
FEATURE_OPS = ("add", "update", "remove")
FEATURE_PRIORITIES = ("P0", "P1", "P2")
QUESTION_KINDS = (
    "single",
    "multi",
    "endpoints",
    "tech_stack",
    "confirm",
    "number",
    "text",
    "fields",
    "table",
)
OPTIONED_QUESTION_KINDS = ("single", "multi", "confirm")
STEP_TYPES = ("process", "decision", "approval", "notification", "handoff")
CLARIFY_EMPTY_FIELDS = (
    ("system_features", "功能清单"),
    ("matched_solution_codes", "命中的行业方案编码"),
    ("matched_module_codes", "命中的功能模块编码"),
    ("flows", "业务流程"),
    ("intents", "业务意图"),
)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _question_text(question: Any) -> str:
    if isinstance(question, str):
        return question
    return f"{_text(question.get('question'))} {_text(question.get('why'))}"


def _wording_problems(label: str, text: str) -> list[str]:
    problems: list[str] = []
    currency = guard_rules.find_currency(text)
    if currency:
        problems.append(f"{label}里出现了货币金额「{currency}」，请改成不带金额的业务描述")
    jargon = guard_rules.find_word(text, "wordlists.jargon")
    if jargon:
        problems.append(f"{label}里有技术黑话「{jargon}」，请改成大白话")
    return problems


def _option_problems(question_label: str, options: Any) -> list[str]:
    low, high = guard_rules.get_range("requirement.options")
    title_low, title_high = guard_rules.get_range("requirement.optionTitleChars")
    vague = {word.lower() for word in guard_rules.get_list("wordlists.vagueOptions")}
    problems: list[str] = []
    if not isinstance(options, list) or not low <= len(options) <= high:
        count = len(options) if isinstance(options, list) else 0
        problems.append(f"{question_label}要给 {low}~{high} 个选项，当前 {count} 个")
        return problems
    for position, option in enumerate(options, 1):
        label = f"{question_label}的第 {position} 个选项"
        if not isinstance(option, dict):
            problems.append(f"{label}不是对象")
            continue
        title, value = _text(option.get("label")), _text(option.get("value"))
        if not title_low <= len(title) <= title_high:
            problems.append(f"{label}标题「{title}」要 {title_low}~{title_high} 字")
        if not value:
            problems.append(f"{label}缺少完整确认口径")
        for text in (title, value):
            if text.lower() in vague:
                problems.append(f"{label}「{text}」是空泛说法，必须给出贴合当前业务的具体口径")
        problems.extend(_wording_problems(label, f"{title} {value}"))
    return problems


def _question_problems(questions: list[Any]) -> list[str]:
    low, high = guard_rules.get_range("requirement.questions")
    if not low <= len(questions) <= high:
        return [f"澄清问题要 {low}~{high} 条，当前 {len(questions)} 条"]
    problems: list[str] = []
    for index, question in enumerate(questions, 1):
        label = f"第 {index} 个问题"
        if not isinstance(question, dict):
            problems.append(f"{label}不是对象")
            continue
        text = _text(question.get("question"))
        if not text:
            problems.append(f"{label}缺少问题内容")
        if not _text(question.get("why")):
            problems.append(f"{label}必须说明为什么要确认（why）")
        kind = _text(question.get("kind")).lower()
        if kind and kind not in QUESTION_KINDS:
            problems.append(f"{label}的 kind 只能是 {' / '.join(QUESTION_KINDS)}")
        problems.extend(_wording_problems(label, text))
        # 结构化形态的选项由前端按预设渲染，不走普通选项校验。
        if kind in OPTIONED_QUESTION_KINDS:
            problems.extend(_option_problems(label, question.get("options")))
    return problems


def _page_problems(own: str, feat: dict[str, Any], layer: str, project_name: str) -> list[str]:
    if layer == "backend":
        return []
    page = _text(feat.get("page"))
    if not page:
        return [f"{own}是前端功能，必须填所属页面 page"]
    names = (project_name, feat.get("module_l1"), feat.get("module_l2"))
    placeholders = {_text(item) for item in names}
    if page in placeholders - {""}:
        return [f"{own}的所属页面「{page}」只是项目名或模块名，请写到具体页面"]
    return []


def _field_problems(
    own: str, feat: dict[str, Any], endpoints: list[str], project_name: str
) -> list[str]:
    """新增功能的必填与枚举：origin / priority / terminal / role / layer / page。"""
    problems: list[str] = []
    origin = _text(feat.get("origin")).lower()
    layer = _text(feat.get("layer")).lower()
    priority = _text(feat.get("priority")).upper()
    terminal = _text(feat.get("terminal"))
    if origin not in FEATURE_ORIGINS:
        problems.append(f"{own}的 origin 只能是 {' / '.join(FEATURE_ORIGINS)}")
    if priority not in FEATURE_PRIORITIES:
        problems.append(f"{own}的 priority 只能是 {' / '.join(FEATURE_PRIORITIES)}")
    if not terminal:
        problems.append(f"{own}缺少使用端 terminal")
    elif endpoints and terminal not in endpoints:
        problems.append(f"{own}的使用端「{terminal}」不在项目适用终端里：{'、'.join(endpoints)}")
    if not _text(feat.get("role")):
        problems.append(f"{own}缺少主要使用角色 role")
    if layer not in FEATURE_LAYERS:
        problems.append(f"{own}的 layer 只能是 {' / '.join(FEATURE_LAYERS)}")
    else:
        problems.extend(_page_problems(own, feat, layer, project_name))
    return problems


def _origin_problems(own: str, feat: dict[str, Any]) -> list[str]:
    """共创功能必须写验收标准；复用与变体必须写命中的标准功能编码。"""
    origin = _text(feat.get("origin")).lower()
    if origin == "greenfield":
        low, high = guard_rules.get_range("requirement.acceptanceCount")
        count = len([item for item in feat.get("acceptance") or [] if _text(item)])
        if not low <= count <= high:
            return [f"{own}是库外共创功能，验收标准要 {low}~{high} 条，当前 {count} 条"]
    if origin in ("reuse", "variant") and not _text(feat.get("atom_code")):
        label = "标准复用" if origin == "reuse" else "变体"
        return [
            f"{own}判为{label}，必须填命中的标准功能编码 atom_code；没有命中就改判为 greenfield"
        ]
    return []


def _feature_problems(features: list[Any], endpoints: list[str], project_name: str) -> list[str]:
    problems: list[str] = []
    for index, feat in enumerate(features, 1):
        label = f"第 {index} 个功能"
        if not isinstance(feat, dict):
            problems.append(f"{label}不是对象")
            continue
        name = _text(feat.get("name"))
        if not name:
            problems.append(f"{label}缺少功能名称")
            continue
        own = f"{label}「{name}」"
        op = _text(feat.get("op") or "add").lower()
        if op not in FEATURE_OPS:
            problems.append(f"{own}的 op 只能是 {' / '.join(FEATURE_OPS)}")
            continue
        # 修改/移除只要求指向真实需求；指向是否存在由 submission_problems 查库复核。
        if op != "add":
            if not _text(feat.get("target_code")) and not _text(feat.get("target_name")):
                verb = "修改" if op == "update" else "移除"
                problems.append(f"{own}标记为{verb}，必须填项目里已有需求的编码或名称")
            problems.extend(_wording_problems(own, f"{name} {_text(feat.get('description'))}"))
            continue
        problems.extend(_field_problems(own, feat, endpoints, project_name))
        problems.extend(_origin_problems(own, feat))
        acceptance = [_text(item) for item in feat.get("acceptance") or [] if _text(item)]
        wording = " ".join(
            [name, _text(feat.get("description")), _text(feat.get("role")), _text(feat.get("page"))]
        )
        problems.extend(_wording_problems(own, " ".join([wording, *acceptance])))
    return problems


def _flow_problems(flows: list[Any]) -> list[str]:
    problems: list[str] = []
    for index, flow in enumerate(flows, 1):
        label = f"第 {index} 个流程"
        if not isinstance(flow, dict):
            problems.append(f"{label}不是对象")
            continue
        title = _text(flow.get("title"))
        if not title:
            problems.append(f"{label}缺少名称")
        raw_steps = flow.get("steps")
        steps: list[Any] = raw_steps if isinstance(raw_steps, list) else []
        if len(steps) < 2:
            problems.append(f"{label}「{title}」至少要 2 个节点，当前 {len(steps)} 个")
        for position, step in enumerate(steps, 1):
            step_label = f"{label}的第 {position} 个节点"
            if not isinstance(step, dict) or not _text(step.get("label")):
                problems.append(f"{step_label}缺少名称")
            elif _text(step.get("step_type")) and _text(step.get("step_type")) not in STEP_TYPES:
                problems.append(f"{step_label}的 step_type 只能是 {' / '.join(STEP_TYPES)}")
    return problems


def requirement_problems(
    data: dict[str, Any],
    *,
    endpoints: list[str],
    clarify_rounds: int,
    project_name: str,
) -> list[str]:
    """模型提交的需求装配结果是否合规；返回问题清单，空表示通过。"""

    def rows(key: str) -> list[Any]:
        value = data.get(key)
        return value if isinstance(value, list) else []

    if _text(data.get("phase")) != "clarify":
        problems = _feature_problems(rows("system_features"), endpoints, project_name)
        problems.extend(_flow_problems(rows("flows")))
        for question in rows("questions"):
            text = _question_text(question)
            problems.extend(_wording_problems("补充问题", text))
        return problems
    problems = [
        f"澄清阶段不要提交{label}，只提问题" for key, label in CLARIFY_EMPTY_FIELDS if rows(key)
    ]
    max_rounds = guard_rules.get_int("requirement.maxConsecutiveClarifyRounds")
    if clarify_rounds >= max_rounds:
        problems.append(f"已经连续追问 {clarify_rounds} 轮，本轮必须给出装配结果，不能再只提问题")
    problems.extend(_question_problems(rows("questions")))
    return problems


def clarify_rounds(session: Session, actor: Actor, project_id: str) -> int:
    """此前已连续追问了几轮：最近几轮都停在澄清阶段，一旦出现装配轮就归零。"""
    intents = session.exec(
        select(AgentAssemblyRun.request_intent)
        .where(
            AgentAssemblyRun.tenant_id == actor.tenant_id,
            AgentAssemblyRun.project_id == project_id,
        )
        .order_by(col(AgentAssemblyRun.created_at).desc(), col(AgentAssemblyRun.id).desc())
        .limit(10)
    ).all()
    rounds = 0
    for intent in intents:
        if not isinstance(intent, dict) or intent.get("phase") != "clarify":
            break
        rounds += 1
    return rounds


def _asset_code_problems(
    session: Session, actor: Actor, features: list[dict[str, Any]]
) -> list[str]:
    codes = sorted({_text(feat.get("atom_code")) for feat in features} - {""})
    if not codes:
        return []
    published = {
        str(code)
        for code in session.exec(
            select(Atom.code).where(
                Atom.tenant_id == actor.tenant_id,
                col(Atom.code).in_(codes),
                col(Atom.status) == "published",
            )
        ).all()
    }
    return [
        f"引用的标准功能编码 {code} 不存在或未发布，严禁编造；请重新检索后再提交"
        for code in codes
        if code not in published
    ]


def _catalog_code_problems(session: Session, actor: Actor, data: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    sol_codes = sorted({_text(c) for c in (data.get("matched_solution_codes") or []) if _text(c)})
    if sol_codes:
        active_sols = {
            str(code)
            for code in session.exec(
                select(IndustrySolution.code).where(
                    IndustrySolution.tenant_id == actor.tenant_id,
                    col(IndustrySolution.code).in_(sol_codes),
                    col(IndustrySolution.status) == "active",
                )
            ).all()
        }
        problems.extend(
            f"引用的 L1 行业方案编码 {code} 不存在或未启用，严禁编造；请检索确认后再提交"
            for code in sol_codes
            if code not in active_sols
        )
    mod_codes = sorted({_text(c) for c in (data.get("matched_module_codes") or []) if _text(c)})
    if mod_codes:
        active_mods = {
            str(code)
            for code in session.exec(
                select(ModuleVariant.code).where(
                    ModuleVariant.tenant_id == actor.tenant_id,
                    col(ModuleVariant.code).in_(mod_codes),
                    col(ModuleVariant.status) == "active",
                )
            ).all()
        }
        problems.extend(
            f"引用的 L2 功能模块编码 {code} 不存在或未启用，严禁编造；请检索确认后再提交"
            for code in mod_codes
            if code not in active_mods
        )
    return problems


def _target_problems(
    session: Session, actor: Actor, project_id: str, features: list[dict[str, Any]]
) -> list[str]:
    problems: list[str] = []
    for feat in features:
        op = _text(feat.get("op") or "add").lower()
        if op not in ("update", "remove"):
            continue
        if _resolve_requirement_target(session, actor, project_id, feat) is not None:
            continue
        target = _text(feat.get("target_code") or feat.get("target_name") or feat.get("name"))
        verb = "修改" if op == "update" else "移除"
        problems.append(
            f"标记为{verb}的需求「{target}」在项目里找不到，请先查项目范围确认已有需求的编码或名称"
        )
    return problems


def submission_problems(
    session: Session,
    actor: Actor,
    project: Any,
    data: dict[str, Any],
    features: list[dict[str, Any]],
) -> list[str]:
    """落库前权威复核：格式硬规则，加上编码与变更目标必须真实存在。"""
    return [
        *requirement_problems(
            data,
            endpoints=list(project.endpoints or []),
            clarify_rounds=clarify_rounds(session, actor, project.id),
            project_name=_text(project.name),
        ),
        *_asset_code_problems(session, actor, features),
        *_catalog_code_problems(session, actor, data),
        *_target_problems(session, actor, project.id, features),
    ]
