"""调用专职文档智能体，校验自动生成的正文并补入可复核的清单事实。"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
from collections.abc import Callable
from typing import Any

from app.prototype import paths
from app.services import ai_concurrency, ai_config_service
from app.services.ai_document_render import add_references
from app.services.ai_document_validation import validate_customer_text, validate_draft
from app.services.ai_requirement_reply import classify_node_model_error
from app.services.project_document.markdown import render_markdown

logger = logging.getLogger(__name__)
type Data = dict[str, Any]
ProgressCallback = Callable[[str, str], None]
_PROGRESS_PREFIX = "__ATOMICREQ_PROGRESS__:"
_SAFE_CHINESE_PREFIXES = (
    "连续 ",
    "第 ",
    "客户版",
    "内部版",
    "模型未调用",
    "文档",
    "输入 ",
    "缺少",
    "原型",
)


def _format_agent_error(raw: Any) -> str:
    """保留可操作的中文校验/业务错误，同时仍归类余额不足/凭据/限流等模型错误。"""
    classified = classify_node_model_error(raw, "")
    if classified:
        return classified
    text = str(raw or "").strip()
    if text and text.startswith(_SAFE_CHINESE_PREFIXES):
        return text[:280]
    return "文档撰写失败，请重试"


def _drain_stderr(pipe: Any, chunks: list[str], on_progress: ProgressCallback | None) -> None:
    if pipe is None:
        return
    for line in iter(pipe.readline, ""):
        if line.startswith(_PROGRESS_PREFIX):
            raw_event = line[len(_PROGRESS_PREFIX) :].strip()
            if on_progress is not None:
                try:
                    event = json.loads(raw_event)
                    stage = str(event.get("stage") or "writing")
                    message = str(event.get("message") or "").strip()
                    if message:
                        on_progress(stage, message)
                except json.JSONDecodeError:
                    pass
        else:
            chunks.append(line)


_progress_local = threading.local()


def _invoke_document_agent(payload: Data) -> Data:
    on_progress: ProgressCallback | None = getattr(_progress_local, "cb", None)
    node = shutil.which("node")
    cli = paths.AGENT_CODE_DIR / "requirement-document-agent" / "src" / "cli.js"
    if not node or not cli.is_file():
        raise ValueError("需求文档智能体未安装完整，请检查运行环境")
    if not ai_config_service.model_available(agent_id="requirement-document-agent")[0]:
        raise ValueError("请先在智能体中心设置可用的默认模型")
    stderr_chunks: list[str] = []
    stdout_text = ""
    returncode = -1
    try:
        with ai_concurrency.sync_agent_slot():
            proc = subprocess.Popen(
                [node, str(cli)],
                cwd=paths.AGENT_CODE_DIR,
                env=ai_config_service.agent_env(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            reader = threading.Thread(
                target=_drain_stderr,
                args=(proc.stderr, stderr_chunks, on_progress),
                daemon=True,
            )
            reader.start()
            try:
                if proc.stdin is not None:
                    proc.stdin.write(json.dumps(payload, ensure_ascii=False))
                    proc.stdin.close()
                stdout_text = proc.stdout.read() if proc.stdout is not None else ""
                returncode = proc.wait(timeout=180)
            except subprocess.TimeoutExpired as exc:
                proc.kill()
                proc.wait(timeout=5)
                raise ValueError("需求文档智能体响应超过 180 秒，请稍后重试") from exc
            finally:
                reader.join(timeout=2)
    except OSError as exc:
        raise ValueError("需求文档智能体启动失败，请检查运行环境") from exc
    try:
        result = json.loads(stdout_text)
    except json.JSONDecodeError as exc:
        logger.warning(
            "文档智能体输出非 JSON rc=%s stderr=%s", returncode, "".join(stderr_chunks)[:300]
        )
        raise ValueError("需求文档智能体未正常返回，请稍后重试") from exc
    if not isinstance(result, dict) or returncode != 0:
        raise ValueError("需求文档智能体运行异常，请稍后重试")
    if result.get("ok") is not True:
        raw_error = result.get("error")
        logger.warning("文档智能体返回失败 model=%s error=%s", result.get("model"), raw_error)
        raise ValueError(_format_agent_error(raw_error))
    if not isinstance(result.get("model"), str) or not result["model"].strip():
        raise ValueError("未能确认生成文档的模型，请检查智能体配置")
    return result


def _validate_sources(payload: Data) -> None:
    """同一批预分配编号产生表格、验收与追踪矩阵，避免模型二次抄写关联关系。"""
    features = payload["requirements"]
    cases = payload["acceptance"]
    quality = payload["nonFunctional"]
    if not features or not cases or any(not f["acceptance_ids"] for f in features):
        raise ValueError("没有已纳入且可追踪的需求，请先确认需求范围")
    indexes = {
        "fr": [f["code"] for f in features],
        "ac": [c["code"] for c in cases],
        "nfr": [q["code"] for q in quality],
        "tbd": [p[0] for p in payload["pending"]],
    }
    if indexes != payload["ids"] or any(len(ids) != len(set(ids)) for ids in indexes.values()):
        raise ValueError("需求、验收或待确认编号有重复或缺失，请重新核对来源")
    forward = [(f["code"], ac) for f in features for ac in f["acceptance_ids"]]
    reverse = [(c["feature"], c["code"]) for c in cases]
    nfr = {(q["code"], q["feature"], q["acceptance"]) for q in quality}
    if sorted(forward) != sorted(reverse) or nfr != {
        (c["quality"], c["feature"], c["code"]) for c in cases if c["quality"]
    }:
        raise ValueError("需求与验收关联不一致，请核对功能清单")
    pending = {f["code"]: f["pending_id"] for f in features}
    if any(not c["result"] and pending[c["feature"]] not in indexes["tbd"] for c in cases):
        raise ValueError("未明确的验收结果缺少待确认编号")


def _block_chars(block: Data) -> int:
    if block["type"] in ("paragraph", "heading"):
        return len(block["text"])
    if block["type"] == "bullets":
        return sum(len(item) for item in block["items"])
    if block["type"] == "table":
        return sum(len(cell) for row in block["rows"] for cell in row)
    return 0


def _check_scope_depth(draft: Data, payload: Data) -> None:
    """要求第 4 章覆盖清单且配有精炼的业务要点说明，不逼模型写冗长散文。"""
    sections = {s["id"]: s["blocks"] for s in draft["sections"]}
    scope_blocks = sections["scope"]
    narrative_chars = sum(_block_chars(b) for b in scope_blocks if b["type"] != "table")
    feature_count = len(payload["requirements"])
    min_narrative = min(80, 30 * feature_count)
    if narrative_chars < min_narrative:
        raise ValueError(
            "第 4 章各业务域表格下方请补充精炼的业务联动与边界要点，不要只交空白表格。"
        )
    authored_scope = sum(_block_chars(b) for b in scope_blocks)
    other_max = max(
        (
            sum(_block_chars(b) for b in blocks)
            for sid, blocks in sections.items()
            if sid != "scope"
        ),
        default=0,
    )
    if authored_scope < other_max:
        raise ValueError(
            "第 4 章功能需求应是全文最核心的章节。"
            "请精简其他章节的空话，在第 4 章用清晰表格和要点讲清各业务域的功能、联动与边界。"
        )


def _finalize(draft: Data, payload: Data, phase: str) -> Data:
    _check_scope_depth(draft, payload)
    add_references(draft, payload, phase)
    text = render_markdown(draft)
    if payload["audience"] == "customer":
        validate_customer_text(text)
    scope = text.split("\n## 4 功能需求\n", 1)[1].split("\n## 5 非功能需求\n", 1)[0]
    return {**draft, "copy_text": text, "functional_majority": len(scope) * 2 > len(text)}


def _length_guidance(payload: Data) -> str:
    """只提供本次运行期事实范围计数；写作策略与受众规范统一由提示词中心配置驱动。"""
    count = len(payload["requirements"])
    audience_label = (
        "内部评审版（internal）" if payload["audience"] == "internal" else "客户交付版（customer）"
    )
    return f"本次纳入功能数：{count} 项｜目标受众：{audience_label}。"


def write_document(
    payload: Data,
    phase: str,
    *,
    on_progress: ProgressCallback | None = None,
) -> Data:
    """任何失败都不使用模板顶替。只有结构或内容校验失败会向模型反馈一次。"""
    if phase not in ("draft", "final") or payload.get("audience") not in ("customer", "internal"):
        raise ValueError("文档阶段或阅读对象无效")
    _validate_sources(payload)
    notes = _length_guidance(payload)
    feedback = ""
    prev_cb = getattr(_progress_local, "cb", None)
    _progress_local.cb = on_progress
    try:
        for attempt in range(2):
            if on_progress and attempt > 0:
                on_progress("repairing", f"服务端校验未通过，正在第 {attempt + 1} 轮自动重写…")
            result = _invoke_document_agent(
                {
                    **payload,
                    "phase": phase,
                    "repairFeedback": feedback,
                    "writingGuidance": notes,
                }
            )
            try:
                draft = validate_draft(result.get("data"), payload)
            except ValueError as exc:
                feedback = str(exc)
                continue
            if phase == "final" and draft["conflicts"]:
                raise ValueError("原型和已确认需求存在分歧，请先核对并回写需求，再生成正式版")
            try:
                document = _finalize(draft, payload, phase)
                if payload["audience"] == "customer":
                    model = result["model"].split("/", 1)[-1]
                    if model and model in document["subtitle"]:
                        raise ValueError("客户版标题不应披露内部模型信息")
                return {**document, "model": result["model"]}
            except ValueError as exc:
                feedback = str(exc)
        raise ValueError(f"文档两次校验未通过。{feedback}")
    finally:
        _progress_local.cb = prev_cb
