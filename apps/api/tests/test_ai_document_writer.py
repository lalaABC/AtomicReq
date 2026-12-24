"""离线覆盖模型提交、内容校验、自动修订和输出追踪。"""

import io
import json
import subprocess
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pytest
from app.services import ai_document_writer as writer
from app.services.ai_requirement_document_source import (
    SCOPE_HEADERS,
    SECTION_OUTLINE,
    build_document_payload,
)
from app.services.project_document.assembly import _build_item, build_context_from_items
from app.services.project_document.constants import ExportAudience


def _payload(audience: ExportAudience = "customer"):
    project = {"id": "p", "name": "资料库", "code": "P-01", "revision": 2, "total_hours": 14}
    rows = [
        {
            "code": code,
            "name": name,
            "module_path": group,
            "origin": "greenfield",
            "priority": "P0",
            "role": "经办人",
            "terminal": "网页端",
            "description": description,
            "project_rules": ["仅在已选目录内办理"],
            "estimate": {"product": 1, "design": 0, "frontend": 1, "backend": 4, "test": 1},
            "acceptance_overrides": [
                {
                    "scenario": "已有资料",
                    "given": "已选中目录",
                    "when": "打开资料列表",
                    "then": "两秒内显示列表",
                    "category": "performance",
                },
                {"scenario": "目录为空", "then": "提示没有资料", "category": "exception"},
            ],
        }
        for code, name, group, description in [
            ("R-01", "查询资料", "资料管理", "按编号查询已归档文件"),
            ("R-02", "导出目录", "目录管理", "导出指定的文件目录"),
        ]
    ]
    items = [_build_item(None, "t", r, {}, allow_asset_lookup=False) for r in rows]
    ctx = build_context_from_items(project, items, "internal", [{"question": "是否需要提交原件"}])
    return build_document_payload(ctx, None, audience)


def _result(payload):
    prose = [
        "本次说明资料查询和导出范围。",
        "按归档编号找出所需资料。",
        "经办人处理已选目录下的文件。",
        "",
        "以资料列表的展示时间为准。",
        "使用已归档文件。",
        "先查询，再复核目录内容。",
        "目录调整后同步复核查询范围。",
        "本期包含查询和导出。",
        "本版依据已纳入清单。",
    ]
    sections = [
        {"id": key, "title": label, "blocks": [{"type": "paragraph", "text": text}]}
        for (key, label), text in zip(SECTION_OUTLINE, prose, strict=True)
    ]
    sections[0]["blocks"] = [
        {"type": "heading", "level": 3, "text": "1.1 编写目的"},
        {"type": "paragraph", "text": "本次说明资料查询和导出范围。"},
        {"type": "heading", "level": 3, "text": "1.2 本期范围与边界"},
        {"type": "paragraph", "text": "本期包含查询和导出。"},
        {"type": "heading", "level": 3, "text": "1.3 关键业务术语"},
        {"type": "paragraph", "text": "目录指经办人选定的资料范围。"},
        {"type": "heading", "level": 3, "text": "1.4 依据与参考资料"},
        {"type": "paragraph", "text": "本版依据已纳入清单。"},
    ]
    details = {
        "查询资料": {
            "业务联动": [
                "经办人先明确所选目录和资料编号，再从资料列表中定位对应文件。"
                "同一个编号出现在多个目录时，要能区分文件所属的目录。"
            ],
            "关键边界": [
                "查询结果只对应所选目录，范围之外的文件不展示。"
                "若查到范围外的文件，先核查目录选择是否正确。",
                "目录为空时明确提示没有资料，与页面加载未完成区分开。"
                "走查时先选有资料的目录，再换成空目录核对提示。",
            ],
            "走查与待确认": [
                "同一编号出现在多个目录时，核对能否区分文件所属目录。"
                "编号来源调整后要复核结果归属是否变化。",
                "其他目录的资料是否允许跨目录查询，尚需结合业务确认。"
                "确认前按所选目录内的资料办理。",
            ],
        },
        "导出目录": {
            "业务联动": [
                "经办人对照已选定的目录核对导出对象，未选中的目录不在办理范围内。"
                "导出前要核清目标目录与查询时使用的目录是否相同。"
            ],
            "关键边界": [
                "导出内容与本次选择的范围逐一比对。可取一份已知归档资料，按编号确认资料所属。",
                "目录没有资料时先查看空目录提示，再核对是否仍需提供空目录文件。"
                "空目录不导出任何资料。",
            ],
            "走查与待确认": [
                "查询后切换目录时，导出对象以哪个时间点为准需负责人确认。"
                "确认后记录在案，避免把上一次查询结果当作本次导出范围。",
                "调整导出内容时先区分展示方式变化与归档范围扩大。"
                "归档范围扩大要同步确认原有查询规则是否仍然适用。",
            ],
        },
    }
    scope = []
    for feature in payload["requirements"]:
        row = [
            feature["code"],
            feature["name"],
            feature["scope"],
            "只使用当前选中的目录",
            "空目录提示没有资料",
        ]
        scope.append({"type": "table", "headers": SCOPE_HEADERS, "rows": [row]})
        for name, items in details[feature["name"]].items():
            scope.append({"type": "heading", "level": 3, "text": name})
            scope.append({"type": "bullets", "items": items})
    sections[3]["blocks"] = scope
    return {
        "ok": True,
        "model": "provider/model",
        "data": {
            "title": "资料库需求规格说明书",
            "subtitle": "核对档案的查询和导出范围",
            "sections": sections,
            "conflicts": [],
        },
    }


@pytest.mark.parametrize("audience", ["customer", "internal"])
def test_model_writes_and_server_binds_business_facts(audience):
    payload = _payload(audience)
    result = _result(payload)
    original = deepcopy((payload, result))
    with patch.object(writer, "_invoke_document_agent", return_value=result) as invoke:
        doc = writer.write_document(payload, "final")
    invoke.assert_called_once()
    assert original == (payload, result)
    assert doc["model"] == result["model"]
    text = doc["copy_text"]
    assert doc["functional_majority"] and "版本修订记录" in text and "正式版" in text
    assert "1.5 需求表述约定" not in text
    assert doc["subtitle"] == "核对档案的查询和导出范围"
    assert "客户交付版 ·" not in doc["subtitle"] and "内部评审版 ·" not in doc["subtitle"]
    assert "核对档案的查询和导出范围" in text
    body = text.split("## 4 功能需求")[1].split("## 5 非功能需求")[0]
    assert len(body) * 2 > len(text) and body.count("异常与验收") == 2
    if audience == "internal":
        assert "14.00 ÷ 8 ≈ 1.75" in text
        assert "AC-01　FR-01-01、NFR-PER-01" in text
        assert "| FR-01-01 | AC-01、AC-02 |" in text and "| NFR-PER-01 | AC-01 |" in text
        assert "五岗位工时明细" in text
        assert "已选中目录" in text
        assert "是否需要提交原件" in text
    else:
        assert "需求 1.1" in text and "验收 01" in text
        assert "工作量汇总" not in text and "1.75 人天" not in text
        assert "FR-01-01" not in text and "AC-01" not in text and "NFR-PER-01" not in text
        assert "追踪矩阵" not in text and "总工时 T = Σ" not in text
        assert "五岗位工时明细" not in text
        assert "已选中目录" not in text
        assert "是否需要提交原件" not in text


def test_failed_coverage_requests_one_repair_without_leaking_content():
    payload = _payload()
    good = _result(payload)
    bad = deepcopy(good)
    bad["data"]["sections"][3]["blocks"] = bad["data"]["sections"][3]["blocks"][:2]
    with patch.object(writer, "_invoke_document_agent", side_effect=[bad, good]) as invoke:
        assert writer.write_document(payload, "draft")["functional_majority"]
    assert invoke.call_count == 2
    feedback = invoke.call_args.args[0]["repairFeedback"]
    assert "一组一表" in feedback and "查询资料" not in feedback


def test_guidance_and_relaxed_professional_writing_rules():
    customer_payload = _payload("customer")
    internal_payload = _payload("internal")
    assert "客户交付版" in writer._length_guidance(customer_payload)
    assert "2 项" in writer._length_guidance(customer_payload)
    assert "内部评审版" in writer._length_guidance(internal_payload)

    doc_prompt = (
        Path(__file__).resolve().parents[3]
        / "apps/agents/requirement-document-agent/prompts/requirement-document.md"
    ).read_text(encoding="utf-8")
    assert "精炼短要点" in doc_prompt
    assert "定制差异" in doc_prompt

    # 1. 自然中文量词（如 1 次、3 条）及中文数字等价表达（输入「两秒」→ 正文「2 秒」）不误杀。
    response = _result(customer_payload)
    response["data"]["sections"][3]["blocks"][2]["items"][0] = (
        "> 经办人每次发起 1 次查询，系统按 3 条已确认规则在 2 秒内返回当前目录列表。"
    )
    with patch.object(writer, "_invoke_document_agent", return_value=response):
        doc = writer.write_document(customer_payload, "draft")
    assert "1 次查询" in doc["copy_text"] and "2 秒内" in doc["copy_text"]

    # 2. 内部版即使系统附加了大量原问答与工时明细，也不会因总字数比例被误杀。
    internal_payload["questions"] = [[f"历史评审问题 {i}", "详细答复" * 40] for i in range(6)]
    internal_response = _result(internal_payload)
    with patch.object(writer, "_invoke_document_agent", return_value=internal_response):
        internal_doc = writer.write_document(internal_payload, "draft")
    assert "五岗位工时明细" in internal_doc["copy_text"]

    # 3. 2 字或超过 12 字的真实功能名称保留原样，不再强行截断或挂「核对功能短名」。
    short_and_long = build_context_from_items(
        {"id": "p", "name": "工作台", "code": "P-02", "revision": 1, "total_hours": 16},
        [
            _build_item(
                None,
                "t",
                {
                    "code": "REQ-1",
                    "name": "登录",
                    "module_path": "基础能力",
                    "origin": "greenfield",
                    "priority": "P0",
                    "description": "用户按账号密码登录系统",
                    "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 3, "test": 1},
                    "acceptance_overrides": [{"then": "登录成功进入首页"}],
                },
                {},
                allow_asset_lookup=False,
            ),
            _build_item(
                None,
                "t",
                {
                    "code": "REQ-2",
                    "name": "多端统一消息推送与回执管理",
                    "module_path": "基础能力",
                    "origin": "greenfield",
                    "priority": "P1",
                    "description": "向多端发送通知并记录已读回执",
                    "estimate": {"product": 1, "design": 1, "frontend": 2, "backend": 3, "test": 1},
                    "acceptance_overrides": [{"then": "接收端可见通知并回传已读状态"}],
                },
                {},
                allow_asset_lookup=False,
            ),
        ],
        "customer",
        [],
    )
    built = build_document_payload(short_and_long, None, "customer")
    assert [f["name"] for f in built["requirements"]] == ["登录", "多端统一消息推送与回执管理"]
    assert all("核对功能短名" not in row[2] for row in built["pending"])


@pytest.mark.parametrize(
    "invalid", ["hidden", "extra", "duplicates", "amount", "short", "missing", "header"]
)
def test_bad_model_result_is_never_replaced_with_template(invalid):
    payload = _payload()
    response = _result(payload)
    data = response["data"]
    scope = data["sections"][3]["blocks"]
    if invalid == "hidden":
        data["subtitle"] = "权限码 files:read"
    elif invalid == "extra":
        scope[0]["rows"][0][4] = "AC-90"
    elif invalid == "duplicates":
        scope[0]["rows"].append(scope[0]["rows"][0])
    elif invalid == "amount":
        data["subtitle"] = "工时共计 1000 人天"
    elif invalid == "short":
        data["sections"][3]["blocks"] = [scope[0], scope[2]]
    elif invalid == "missing":
        data["sections"].pop()
    elif invalid == "header":
        scope[0]["headers"] = ["错误列"]
    with patch.object(writer, "_invoke_document_agent", return_value=response) as invoke:
        with pytest.raises(ValueError, match="两次校验"):
            writer.write_document(payload, "draft")
        assert invoke.call_count == 2


def test_conflicts_stay_pending_and_prevent_formal_document():
    payload = _payload()
    payload["prototype"] = {"pages": [{"title": "目录"}]}
    result = _result(payload)
    result["data"]["conflicts"] = [
        {"feature": "FR-01-01", "question": "实际目录与约定不符，按哪版？"}
    ]
    with patch.object(writer, "_invoke_document_agent", return_value=result) as invoke:
        draft = writer.write_document(payload, "draft")
        assert "实际目录与约定不符，按哪版？" in draft["copy_text"]
        assert "待确认 01" in draft["copy_text"]
        with pytest.raises(ValueError, match="先核对"):
            writer.write_document(payload, "final")
    assert invoke.call_count == 2


def test_source_integrity_before_agent_and_immutable_standard_text():
    payload = _payload()
    payload["requirements"][0]["is_standard"] = True
    result = _result(payload)
    result["data"]["sections"][3]["blocks"][0]["rows"][0][2] = "不应接受的标准能力改写"
    with patch.object(writer, "_invoke_document_agent", return_value=result) as invoke:
        assert "不应接受" not in writer.write_document(payload, "draft")["copy_text"]
        payload["acceptance"][0]["feature"] = "FR-02-01"
        with pytest.raises(ValueError, match="关联不一致"):
            writer.write_document(payload, "draft")
    invoke.assert_called_once()


class _FakeAgentProcess:
    """替代 subprocess.Popen：记录 wait 收到的超时秒数，可按需在 180 秒处抛超时。"""

    def __init__(self, stdout_text: str = "", returncode: int = 0, timeout_on_wait: bool = False):
        self.stdin = io.StringIO()
        self.stdout = io.StringIO(stdout_text)
        self.stderr = io.StringIO("")
        self._returncode = returncode
        self._timeout_on_wait = timeout_on_wait
        self.wait_timeouts: list = []
        self.killed = False

    def wait(self, timeout=None):
        self.wait_timeouts.append(timeout)
        if self._timeout_on_wait and timeout == 180:
            raise subprocess.TimeoutExpired(["node"], 180)
        return self._returncode

    def kill(self):
        self.killed = True


def test_subprocess_timeout_and_provider_errors_do_not_echo_request_details():
    with (
        patch.object(writer.ai_config_service, "model_available", return_value=(True, "")),
        patch.object(writer.ai_config_service, "agent_env", return_value={}),
    ):
        timed_out = _FakeAgentProcess(timeout_on_wait=True)
        with patch.object(writer.subprocess, "Popen", return_value=timed_out):
            with pytest.raises(ValueError, match="180 秒"):
                writer.write_document(_payload(), "draft")
        assert timed_out.wait_timeouts[0] == 180
        assert timed_out.killed

        failed = _FakeAgentProcess(stdout_text=json.dumps({"ok": False, "error": "不应透传"}))
        with patch.object(writer.subprocess, "Popen", return_value=failed):
            with pytest.raises(ValueError, match="文档撰写失败") as caught:
                writer.write_document(_payload(), "draft")
        assert "不应透传" not in str(caught.value)


def test_unverified_hours_and_role_recalculation():
    payload = _payload("internal")
    payload["requirements"][0]["estimate"] = {"backend": 7}
    pending = f"TBD-{len(payload['pending']) + 1:02d}"
    payload["pending"].append([pending, "工时汇总", "核对纳入项的工时明细与总数"])
    payload["ids"]["tbd"].append(pending)
    payload["hours"].update(hours_verified=False, pending=pending)
    with patch.object(writer, "_invoke_document_agent", return_value=_result(payload)):
        text = writer.write_document(payload, "draft")["copy_text"]
    assert "待核对" in text and "1.75 人天" not in text


def test_metrics_must_come_from_input_and_customer_checks_cover_server_fields():
    payload = _payload()
    response = _result(payload)
    response["data"]["subtitle"] = "保留资料 900 天"
    with patch.object(writer, "_invoke_document_agent", return_value=response):
        with pytest.raises(ValueError, match="原始数值"):
            writer.write_document(payload, "draft")
    payload["acceptance"][0]["result"] = "内部权限目录"
    with patch.object(writer, "_invoke_document_agent", return_value=_result(payload)):
        with pytest.raises(ValueError, match="受限内容"):
            writer.write_document(payload, "draft")


def test_customer_markdown_rejects_contact_credentials_and_private_address():
    payload = _payload()
    for text in ("王先生 13912345678", "ops@example.com", "密码：Secret_9981"):
        response = _result(payload)
        response["data"]["sections"][1]["blocks"][0]["text"] = text
        with patch.object(writer, "_invoke_document_agent", return_value=response):
            with pytest.raises(ValueError, match="内部编码|受限内容"):
                writer.write_document(payload, "draft")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("测试步骤见下", "内部研发用语或过程说明"),
        ("参考 ASM-38 办理", "内部编号或系统标识"),
        ("files:read", "权限码"),
        ("localhost", "检测到内网地址"),
    ],
)
def test_customer_text_identifies_the_failed_rule_without_echoing_the_value(text, expected):
    with pytest.raises(ValueError, match=expected) as caught:
        writer.validate_customer_text(text)
    assert text not in str(caught.value)


@pytest.mark.parametrize(
    "text",
    [
        "支持账号密码登录和修改密码",
        "用户输入原密码和新密码，校验通过后更新密码",
        "登录密码需满足复杂度要求",
        "密码：需满足复杂度要求",
    ],
)
def test_customer_business_credential_wording_is_not_treated_as_a_secret(text):
    payload = _payload()
    response = _result(payload)
    response["data"]["sections"][1]["blocks"][0]["text"] = text
    with patch.object(writer, "_invoke_document_agent", return_value=response):
        writer.write_document(payload, "draft")


@pytest.mark.parametrize(
    "text",
    [
        "密码：Abcdefg",
        "Authorization: Bearer abcdefghijkl",
        "Token=secretvalue",
        "sk-1234567890123456",
    ],
)
def test_customer_credentials_are_rejected_without_echoing_the_secret(text):
    with pytest.raises(ValueError, match="检测到登录凭据") as caught:
        writer.validate_customer_text(text)
    assert text.split(":", 1)[-1].split("=", 1)[-1] not in str(caught.value)


def test_cross_references_use_known_identifiers_and_preserve_mapping():
    payload = _payload("internal")
    draft = _result(payload)["data"]
    line = draft["sections"][7]["blocks"][0]
    line["text"] = "FR-01-01 关联 AC-01。"
    writer.validate_draft(draft, payload)
    for bad in ("FR-02-01 关联 AC-01。", "FR-92-01 对应 AC-17。"):
        line["text"] = bad
        with pytest.raises(ValueError, match="编号"):
            writer.validate_draft(draft, payload)


def test_approved_identity_is_bound_to_feature_id():
    payload = _payload()
    response = _result(payload)
    row = response["data"]["sections"][3]["blocks"][0]["rows"][0]
    row[1] = "简写"
    with patch.object(writer, "_invoke_document_agent", return_value=response) as invoke:
        doc = writer.write_document(payload, "draft")
    invoke.assert_called_once()
    result = next(b for b in doc["sections"][3]["blocks"] if b["type"] == "table")["rows"][0]
    requirement = payload["requirements"][0]
    assert result[:2] == ["需求 1.1", requirement["name"]]


def test_flowchart_and_page_inventory_filter_modals():
    payload = _payload("customer")
    payload["flows"] = [
        {
            "title": "资料审批流转",
            "steps": [
                {"label": "提交归档资料", "role": "经办人"},
                {
                    "label": "主管复核",
                    "role": "主管",
                    "decisionLabel": "是否通过",
                    "passLabel": "通过",
                    "exceptionLabel": "退回",
                    "exceptionAction": "退回补充资料",
                    "exceptionLoopBack": True,
                    "exceptionLoopTargetIndex": 0,
                },
                {"label": "正式归档入库", "role": "系统"},
            ],
            "features": ["FR-01-01"],
        }
    ]
    payload["prototype"] = {
        "pages": [
            {"title": "资料列表页", "module": "资料管理", "channel": "admin"},
            {"title": "确认删除弹窗", "module": "资料管理", "channel": "admin"},
            {"title": "筛选抽屉", "module": "资料管理", "channel": "admin"},
            {"title": "导出进度浮层", "module": "目录管理", "channel": "admin", "nav_hidden": True},
        ],
        "open_count": 0,
    }
    payload["requirements"][1]["page"] = "目录导出页"
    payload["requirements"][1]["processes"] = [
        {
            "name": "目录导出复核流程",
            "steps": [
                {"role": "经办人", "type": "填写", "condition": "发起目录导出"},
                {
                    "role": "管理员",
                    "type": "审批",
                    "condition": "校验导出权限",
                    "reject": "经办人重填",
                },
            ],
        }
    ]
    with patch.object(writer, "_invoke_document_agent", return_value=_result(payload)):
        doc = writer.write_document(payload, "draft")
    text = doc["copy_text"]
    # 单域流程自动嵌入到对应业务域下方，且支持功能挂载的标准流程。
    scope_text = text.split("## 4 功能需求")[1].split("## 5 非功能需求")[0]
    assert "#### 业务流程图：资料审批流转" in scope_text and "```mermaid" in scope_text
    assert "#### 业务流程图：目录导出复核流程" in scope_text and "退回：经办人重填" in scope_text
    assert "flowchart LR" in text and "退回补充资料" in text
    assert "S1 --> S2" in text and "未命名节点" not in text
    assert "### 页面清单" in text and "资料列表页" in text and "目录导出页" in text
    assert "确认删除弹窗" not in text and "筛选抽屉" not in text and "导出进度浮层" not in text


def test_combined_table_is_split_using_exact_source_groups():
    payload = _payload()
    result = _result(payload)
    blocks = result["data"]["sections"][3]["blocks"]
    tables = [block for block in blocks if block["type"] == "table"]
    tables[0]["rows"].extend(tables[1]["rows"])
    # 合并成一张表后，三块小标题要带业务域名，系统才知道要点归到哪个域。
    blocks[:] = [tables[0], *[block for block in blocks if block["type"] != "table"]]
    domains = [feature["group"] for feature in payload["requirements"]]
    for index, block in enumerate(blocks[1:]):
        if block["type"] == "heading":
            block["text"] = f"{domains[index // 6]} · {block['text']}"
    with patch.object(writer, "_invoke_document_agent", return_value=result):
        doc = writer.write_document(payload, "draft")
    tables = [b for b in doc["sections"][3]["blocks"] if b["type"] == "table"]
    assert [[row[0] for row in t["rows"]] for t in tables] == [["需求 1.1"], ["需求 2.1"]]


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("identifier", "英文编号"),
        ("internal_view", "内部研发视角"),
        ("jargon", "技术黑话"),
        ("strength", "需求强度"),
        ("subtitle", "版本或阶段标签"),
        ("system_heading", "由系统自动插入"),
        ("long_paragraph", "超过 150 字上限"),
        ("long_bullet", "超过 150 字上限"),
        ("sentences", "超过 2 句"),
        ("intro", "引言缺少"),
        ("missing_block", "表下缺少"),
        ("points", "条要点"),
    ],
)
def test_writing_hard_rules_reject_draft(case, message):  # noqa: C901
    payload = _payload()
    draft = _result(payload)["data"]
    scope = draft["sections"][3]["blocks"]
    match case:
        case "identifier":
            draft["sections"][1]["blocks"][0]["text"] = "详见 FR-01-01 的说明。"
        case "internal_view":
            draft["sections"][1]["blocks"][0]["text"] = "本功能属于标准复用范围。"
        case "jargon":
            draft["sections"][1]["blocks"][0]["text"] = "系统通过接口文档同步数据。"
        case "strength":
            scope[0]["rows"][0][3] = "（必须）只使用当前选中的目录"
        case "subtitle":
            draft["subtitle"] = "客户交付版 · R2 · 初稿"
        case "system_heading":
            draft["sections"][6]["blocks"].append(
                {"type": "heading", "level": 3, "text": "版本修订记录"}
            )
        case "long_paragraph":
            draft["sections"][1]["blocks"][0]["text"] = "说明" * 100
        case "long_bullet":
            scope[2]["items"][0] = "要点" * 100
        case "sentences":
            scope[2]["items"][0] = "先选目录。再查资料。最后导出。"
        case "intro":
            draft["sections"][0]["blocks"] = [{"type": "paragraph", "text": "本次说明范围。"}]
        case "missing_block":
            del scope[3:5]
        case "points":
            scope[4]["items"] = scope[4]["items"][:1]
    with pytest.raises(ValueError, match=message):
        writer.validate_draft(draft, payload)


def test_internal_version_keeps_identifiers_and_technical_terms():
    payload = _payload("internal")
    draft = _result(payload)["data"]
    draft["sections"][1]["blocks"][0]["text"] = "FR-01-01 通过接口文档同步数据，属于标准复用范围。"
    writer.validate_draft(draft, payload)
