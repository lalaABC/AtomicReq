"""离线验证文档后台任务、发布回调、确认与重试，不依赖数据库或模型。"""

import threading
from datetime import timedelta
from unittest.mock import Mock, patch

import pytest
from app.models import DocumentManifest, DocumentVersion, Prototype, PrototypeRun
from app.models.base import utcnow
from app.services import ai_document_jobs as jobs
from app.services import ai_document_versions as versions
from app.services import prototype_run_service
from fastapi import HTTPException
from sqlmodel import Session

from test_project_markdown import ACTOR, _project_source


def _entry(source, status, **overrides):
    return {
        "id": "one",
        "phase": "draft",
        "status": status,
        "source_hash": source.fingerprint,
        "created_at": utcnow().isoformat(),
        **overrides,
    }


def test_review_must_match_current_inputs_and_cannot_overrule_detected_conflict():
    source = _project_source()
    state = versions.generation_state(source, ACTOR, [])
    assert not state["has_prototype"] and state["can_finalize"]
    versions._verify_confirmation(source, state, source.fingerprint, "final", True)
    for fingerprint, confirmed in [(None, True), ("changed", True), (source.fingerprint, False)]:
        with pytest.raises(HTTPException) as failure:
            versions._verify_confirmation(source, state, fingerprint, "final", confirmed)
        assert failure.value.status_code == 409
    source.prototype = {"open_count": 1}
    assert not versions.generation_state(source, ACTOR, [])["can_finalize"]
    source.prototype = {"open_count": 0}
    row = _entry(source, "draft", has_conflicts=True)
    blocked = versions.generation_state(source, ACTOR, [row])
    assert not blocked["can_finalize"]
    with pytest.raises(HTTPException) as failure:
        versions._verify_confirmation(source, blocked, source.fingerprint, "final", True)
    assert "DOCUMENT_PROTOTYPE_CONFLICT" in str(failure.value.detail)
    source.payloads["internal"]["sourceHash"] = "已修正"
    stale = versions.generation_state(source, ACTOR, [row])
    assert stale["status"] == "stale" and stale["can_generate"] and not stale["has_conflicts"]


def test_expiration_and_retries_are_read_only():
    source = _project_source()
    for status, can_retry in (("generating", False), ("failed", True), ("unexpected", True)):
        state = versions.generation_state(source, ACTOR, [_entry(source, status)])
        assert state["can_generate"] == can_retry
    row = _entry(source, "generating", created_at=(utcnow() - timedelta(minutes=16)).isoformat())
    state = versions.generation_state(source, ACTOR, [row])
    assert state["status"] == "failed" and state["can_generate"]
    source.in_progress = True
    state = versions.generation_state(source, ACTOR, [])
    assert not state["can_generate"] and not state["can_finalize"]


def test_duplicate_or_redrawn_prototypes_do_not_start_new_model_calls():
    session = Mock(spec=Session)
    source = _project_source()
    source.prototype = {"id": "proto"}
    row = _entry(source, "draft", with_prototype=True)
    with (
        patch.object(versions.project_service, "require_project_access"),
        patch.object(versions.project_service, "lock_project"),
        patch.object(versions, "history", return_value=[row]),
        patch.object(versions, "current_source", return_value=source),
        patch.object(jobs._pool, "submit") as submit,
    ):
        assert jobs.enqueue(session, ACTOR, "p")["status"] == "ready"
        source.payloads["internal"]["sourceHash"] = "局部重绘"
        jobs.after_prototype_published(session, ACTOR, "p")
        submit.assert_not_called()
        session.commit.assert_not_called()


@pytest.mark.parametrize(
    "mode,routes,expected", [("generate", ["A"], 1), ("plan", ["A"], 0), ("generate", [], 0)]
)
def test_only_published_generation_triggers_after_commit(mode, routes, expected):
    session = Mock(spec=Session)
    prototype = Prototype(id="p", tenant_id="t", project_id="project", name="展示页")
    run = PrototypeRun(id="run", tenant_id="t", prototype_id="p", mode=mode, plan={})
    with patch.object(jobs, "enqueue", side_effect=RuntimeError("模拟投递失败")) as enqueue:
        prototype_run_service.complete_generation(session, ACTOR, prototype, run, routes=routes)
    assert run.status == "completed" and prototype.status == "ready"
    session.commit.assert_called_once()
    assert enqueue.call_count == expected
    if expected:
        enqueue.assert_called_once_with(session, ACTOR, "project", automatic=True)
        session.rollback.assert_called_once()


@pytest.mark.parametrize("failed", [False, True])
def test_both_audiences_publish_together_and_share_conflict_state(failed):
    session = Mock(spec=Session)
    manifest = DocumentManifest(
        tenant_id="t", project_id="p", template_id="tpl", status="generating"
    )
    versions_pair = [
        DocumentVersion(
            tenant_id="t",
            manifest_id=manifest.id,
            content_version=a,
            status="generating",
            content_hash="",
            rendered={"audience": a, "phase": "draft"},
        )
        for a in versions.AUDIENCES
    ]
    session.exec.side_effect = [Mock(one=lambda: manifest), Mock(all=lambda: versions_pair)]
    docs = {
        a: {"copy_text": a, "conflicts": [{}] if a == "internal" else []}
        for a in versions.AUDIENCES
    }
    jobs._finish(
        session, ACTOR, "p", manifest.id, {} if failed else docs, "未通过" if failed else ""
    )
    assert all(v.status == ("failed" if failed else "draft") for v in versions_pair)
    assert (
        all(v.markdown is None for v in versions_pair)
        if failed
        else all(
            v.rendered["has_conflicts"] and v.markdown == v.content_version for v in versions_pair
        )
    )
    session.commit.assert_called_once()


def test_write_both_runs_audiences_concurrently_and_prefers_value_error():
    source = _project_source()
    barrier = threading.Barrier(2, timeout=2.0)

    def fake_write(payload, phase, *, on_progress=None):
        del on_progress
        barrier.wait()
        return {"copy_text": f"{payload['audience']}-{phase}", "conflicts": []}

    with patch.object(jobs, "write_document", side_effect=fake_write):
        result = jobs._write_both(ACTOR, "p1", "mnf_1", source, "draft")
    assert set(result) == {"customer", "internal"}
    assert result["customer"]["copy_text"] == "customer-draft"
    assert result["internal"]["copy_text"] == "internal-draft"

    def fail_mixed(payload, _phase, *, on_progress=None):
        del on_progress
        if payload["audience"] == "customer":
            raise RuntimeError("transient network error")
        raise ValueError("第 4 章正文未过半")

    with (
        patch.object(jobs, "write_document", side_effect=fail_mixed),
        pytest.raises(ValueError, match="第 4 章正文未过半"),
    ):
        jobs._write_both(ACTOR, "p1", "mnf_2", source, "draft")


def test_recover_interrupted_jobs_marks_stale_generating_failed_per_tenant():
    session = Mock(spec=Session)
    manifest = DocumentManifest(
        tenant_id="t1", project_id="p1", template_id="tpl", status="generating"
    )
    pair = [
        DocumentVersion(
            tenant_id="t1",
            manifest_id=manifest.id,
            content_version=a,
            status="generating",
            content_hash="",
            rendered={"audience": a, "phase": "draft"},
        )
        for a in versions.AUDIENCES
    ]
    session.exec.side_effect = [
        Mock(all=lambda: ["t1", "t2"]),
        Mock(all=lambda: [manifest]),
        Mock(all=lambda: pair),
        Mock(all=lambda: []),
    ]
    with patch.object(jobs, "bind_tenant") as bind:
        count = jobs.recover_interrupted_jobs(session)
    assert count == 1
    assert bind.call_count == 2
    assert manifest.status == "failed"
    assert all(v.status == "failed" for v in pair)
    assert all(v.rendered["error"] == jobs.INTERRUPTED_ERROR for v in pair)
    assert all(v.content_hash for v in pair)
    session.commit.assert_called_once()
    session.rollback.assert_called_once()


def test_generating_or_failed_preserves_last_completed_version_for_readonly_reference():
    source = _project_source()
    completed_row = _entry(source, "draft", id="v-good")
    for active_status in ("generating", "failed"):
        latest = _entry(source, active_status, id="v-latest")
        state = versions.generation_state(source, ACTOR, [latest, completed_row])
        assert state["status"] == active_status
        assert state["version_id"] == "v-latest"
        assert state["display_version_id"] == "v-good"

    source.prototype = {"open_count": 2}
    blocked_proto = versions.generation_state(source, ACTOR, [completed_row])
    assert blocked_proto["blocker_kind"] == "prototype_annotations"
    source.prototype = {"open_count": 0}
    conflict_row = _entry(source, "draft", id="v-conflict", has_conflicts=True)
    blocked_conflict = versions.generation_state(source, ACTOR, [conflict_row])
    assert blocked_conflict["blocker_kind"] == "conflicts"


def test_write_both_forwards_extra_instruction_without_mutating_source():
    source = _project_source()
    captured: dict[str, str] = {}

    def fake_write(payload, _phase, *, on_progress=None):
        del on_progress
        captured[payload["audience"]] = payload.get("extraInstruction", "")
        return {"copy_text": payload["audience"], "conflicts": []}

    with patch.object(jobs, "write_document", side_effect=fake_write):
        jobs._write_both(
            ACTOR, "p1", "mnf_3", source, "draft", extra_instruction="重点突出冷链温控审计"
        )

    assert captured == {
        "customer": "重点突出冷链温控审计",
        "internal": "重点突出冷链温控审计",
    }
    assert "extraInstruction" not in source.payloads["customer"]
    assert "extraInstruction" not in source.payloads["internal"]
