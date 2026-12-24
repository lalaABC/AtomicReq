"""Contract tests for AI Prompts & Skills management APIs."""

import json
from pathlib import Path

from app.services import (
    ai_prompt_history,
    ai_prompt_store,
    ai_requirement_chat_run,
    ai_skill_history,
    ai_skills,
    guard_rules,
)


def _write_skill(skills_dir: Path, skill_id: str, title: str) -> None:
    entry = skills_dir / skill_id / "v1" / "SKILL.md"
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(f"# {title}\n", encoding="utf-8")


def _skills_fixture(tmp_path: Path, monkeypatch) -> Path:
    """把智能体包根目录指到临时目录，放一份共用规范与两个内置原型技能。"""
    monkeypatch.setattr(ai_skills.paths, "AGENT_CODE_DIR", tmp_path)
    _write_skill(tmp_path / "prototype-agent" / "skills", "_shared", "项目共享规范")
    _write_skill(tmp_path / "prototype-agent" / "skills", "ui-admin", "管理后台原型")
    _write_skill(tmp_path / "prototype-agent" / "skills", "ui-mobile", "移动端原型")
    state_path = tmp_path / "skills-state.json"
    monkeypatch.setattr(ai_skills, "SKILLS_STATE_PATH", state_path)
    monkeypatch.setattr(ai_skill_history, "HISTORY_DIR", tmp_path / "skill-history")
    return state_path


def _skill_by_id(client, skill_id: str, agent_id: str | None = None) -> dict:
    response = client.get("/api/v1/ai/skills")
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    if agent_id:
        items = [item for item in items if item["agentId"] == agent_id]
    return next(item for item in items if item["id"] == skill_id)


def _prompts_fixture(tmp_path: Path, monkeypatch, prompt_id: str, content: str) -> Path:
    """只留一个提示词，出厂默认指向临时目录，避免测试读写真实的已发布提示词。"""
    seed_dir = tmp_path / "seed"
    seed_dir.mkdir()
    (seed_dir / f"{prompt_id}.md").write_text(content, encoding="utf-8")
    published_dir = tmp_path / "prompts"
    monkeypatch.setattr(ai_prompt_store, "SEED_DIRS", {prompt_id: seed_dir})
    monkeypatch.setattr(ai_prompt_store, "PUBLISHED_DIR", published_dir)
    monkeypatch.setattr(ai_prompt_store, "DRAFT_DIR", tmp_path / "prompt-drafts")
    monkeypatch.setattr(ai_prompt_history, "HISTORY_DIR", tmp_path / "prompt-history")
    return published_dir


def test_prompt_draft_publish_diff_and_restore(client, tmp_path, monkeypatch):
    published_dir = _prompts_fixture(tmp_path, monkeypatch, "requirement", "# 旧需求装配规范\n")

    res = client.get("/api/v1/ai/prompts")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == "requirement"
    assert items[0]["agentName"] == "需求装配智能体"
    assert items[0]["draft"] is None
    base = items[0]["versionId"]
    first_version = ai_requirement_chat_run.requirement_prompt_version()

    # 草稿只存不生效：已发布文件不变，提示词版本号也不变
    draft = client.put(
        "/api/v1/ai/prompts/requirement/draft",
        json={"content": "# 新版售前军师规范\n只问大白话。"},
    )
    assert draft.status_code == 200, draft.text
    assert draft.json()["draft"].startswith("# 新版售前军师规范")
    assert (published_dir / "requirement.md").read_text(encoding="utf-8") == "# 旧需求装配规范\n"
    assert ai_requirement_chat_run.requirement_prompt_version() == first_version

    # 发布：已发布文件更新、草稿清空、提示词版本号跟着变
    published = client.post(
        "/api/v1/ai/prompts/requirement/publish",
        json={"content": "# 新版售前军师规范\n只问大白话。"},
    )
    assert published.status_code == 200, published.text
    assert published.json()["draft"] is None
    assert "新版售前军师规范" in (published_dir / "requirement.md").read_text(encoding="utf-8")
    assert ai_requirement_chat_run.requirement_prompt_version() != first_version
    assert len(client.get("/api/v1/ai/prompts/requirement/history").json()["items"]) == 2

    # 差异：历史版本与当前已发布逐行对比
    diff = client.get(f"/api/v1/ai/prompts/requirement/diff/{base}").json()["diff"]
    assert "-# 旧需求装配规范" in diff
    assert "+# 新版售前军师规范" in diff

    # 恢复：旧版本重新发布成新版本，原版本原样保留
    restored = client.post(f"/api/v1/ai/prompts/requirement/restore/{base}")
    assert restored.status_code == 200, restored.text
    assert restored.json()["content"] == "# 旧需求装配规范\n"
    assert (published_dir / "requirement.md").read_text(encoding="utf-8") == "# 旧需求装配规范\n"
    assert len(client.get("/api/v1/ai/prompts/requirement/history").json()["items"]) == 3
    assert ai_requirement_chat_run.requirement_prompt_version() == first_version

    # 放弃草稿
    client.put(
        "/api/v1/ai/prompts/requirement/draft",
        json={"content": "# 临时草稿\n"},
    )
    discarded = client.delete("/api/v1/ai/prompts/requirement/draft")
    assert discarded.status_code == 200
    assert discarded.json()["draft"] is None

    events = client.get(
        "/api/v1/audit-events", params={"object_type": "ai_prompt", "object_id": "requirement"}
    ).json()
    actions = [event["action"] for event in events]
    assert actions.count("draft") == 2
    assert actions.count("publish") == 1
    assert actions.count("restore") == 1
    assert actions.count("draft_discard") == 1


def test_prompt_content_guard_blocks_draft_and_publish(client, tmp_path, monkeypatch):
    published_dir = _prompts_fixture(
        tmp_path, monkeypatch, "estimate", "# 工时估算规范\n调用 submit_estimate 提交。\n"
    )

    # 未知 id、空内容、超长、删掉提交工具名一律拒绝，草稿和已发布文件都不动
    for prompt_id, content in (
        ("..evil", "# hack"),
        ("estimate", "   "),
        ("estimate", "# 超长" + "字" * 20000),
        ("estimate", "# 工时估算规范\n直接输出 JSON。"),
    ):
        for method, path in (("put", "draft"), ("post", "publish")):
            bad = getattr(client, method)(
                f"/api/v1/ai/prompts/{prompt_id}/{path}", json={"content": content}
            )
            assert bad.status_code == 400, bad.text
    assert (
        "submit_estimate"
        in client.post(
            "/api/v1/ai/prompts/estimate/publish",
            json={"content": "# 工时估算规范\n直接输出 JSON。"},
        ).text
    )
    assert (published_dir / "estimate.md").read_text(encoding="utf-8") == (
        "# 工时估算规范\n调用 submit_estimate 提交。\n"
    )
    assert not (tmp_path / "prompt-drafts").exists()
    assert not (published_dir / "..evil.md").exists()

    # 历史与差异接口同样只认已知提示词与合法版本号
    assert client.get("/api/v1/ai/prompts/..evil/history").status_code == 400
    assert client.get("/api/v1/ai/prompts/estimate/history/..evil").status_code == 400
    assert client.get("/api/v1/ai/prompts/estimate/diff/..evil").status_code == 400

    # 内容和已发布的一样：不产生新版本
    same = client.post(
        "/api/v1/ai/prompts/estimate/publish",
        json={"content": "# 工时估算规范\n调用 submit_estimate 提交。"},
    )
    assert same.status_code == 400
    assert len(client.get("/api/v1/ai/prompts/estimate/history").json()["items"]) == 1


def test_prompts_skills_and_rules_read_require_ai_hub_permission(
    client, bd_client, tmp_path, monkeypatch
):
    _prompts_fixture(tmp_path, monkeypatch, "requirement", "# 需求装配规范\n")
    _skills_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(guard_rules, "OVERRIDE_PATH", tmp_path / "guard-rules.json")

    assert bd_client.get("/api/v1/ai/prompts").status_code == 403
    assert bd_client.get("/api/v1/ai/prompts/requirement/history").status_code == 403
    assert bd_client.get("/api/v1/ai/skills").status_code == 403
    assert (
        bd_client.get(
            "/api/v1/ai/skills/ui-admin/history", params={"agentId": "prototype-agent"}
        ).status_code
        == 403
    )
    assert bd_client.get("/api/v1/ai/guard-rules").status_code == 403
    assert (
        bd_client.put(
            "/api/v1/ai/prompts/requirement/draft", json={"content": "# 需求装配规范\n"}
        ).status_code
        == 403
    )
    assert (
        bd_client.post(
            "/api/v1/ai/prompts/requirement/publish", json={"content": "# 需求装配规范\n"}
        ).status_code
        == 403
    )
    assert bd_client.delete("/api/v1/ai/prompts/requirement/draft").status_code == 403
    assert client.get("/api/v1/ai/prompts").status_code == 200


def test_builtin_skill_file_rules(client, tmp_path, monkeypatch):
    _skills_fixture(tmp_path, monkeypatch)
    ui_dir = tmp_path / "prototype-agent" / "skills" / "ui-admin"

    # 内置视觉技能只能改已有文件，不能新增
    edited = client.put(
        "/api/v1/ai/skills/ui-admin", json={"filename": "v1/SKILL.md", "content": "# 管理后台 v2"}
    )
    assert edited.status_code == 200, edited.text
    assert (ui_dir / "v1" / "SKILL.md").read_text(encoding="utf-8") == "# 管理后台 v2\n"
    added = client.put(
        "/api/v1/ai/skills/ui-admin", json={"filename": "v2/SKILL.md", "content": "# 新增"}
    )
    assert added.status_code == 400
    assert not (ui_dir / "v2").exists()

    # 自定义技能可以带子目录，但文件名不能越界
    nested = client.put(
        "/api/v1/ai/skills/sql-standards",
        json={"agentId": "requirement-agent", "filename": "v1/SKILL.md", "content": "# SQL 规范"},
    )
    assert nested.status_code == 200, nested.text
    nested_file = tmp_path / "requirement-agent" / "skills" / "sql-standards" / "v1" / "SKILL.md"
    assert nested_file.exists()
    for filename in ("../../evil.md", "notes.txt", "a/b/c/d.md"):
        escaped = client.put(
            "/api/v1/ai/skills/sql-standards",
            json={"agentId": "requirement-agent", "filename": filename, "content": "# x"},
        )
        assert escaped.status_code == 400, filename


def test_skill_history_restore_and_delete_snapshot(client, tmp_path, monkeypatch):
    _skills_fixture(tmp_path, monkeypatch)
    agent = "requirement-agent"
    base = "/api/v1/ai/skills/sql-standards"
    history_url = f"{base}/history"

    def history() -> list[dict]:
        res = client.get(history_url, params={"agentId": agent})
        assert res.status_code == 200, res.text
        return res.json()["items"]

    # 新建不留历史；每次改内容前把旧内容存一份，只开关不算改动
    created = client.put(
        base, json={"agentId": agent, "filename": "v1/SKILL.md", "content": "# SQL 规范 v1"}
    )
    assert created.status_code == 200, created.text
    assert history() == []
    for version in ("v2", "v3"):
        saved = client.put(
            base,
            json={"agentId": agent, "filename": "v1/SKILL.md", "content": f"# SQL 规范 {version}"},
        )
        assert saved.status_code == 200, saved.text
    assert client.put(base, json={"agentId": agent, "enabled": False}).status_code == 200
    versions = history()
    assert len(versions) == 2

    version = client.get(
        f"{history_url}/{versions[0]['versionId']}", params={"agentId": agent}
    ).json()
    assert version["files"] == [
        {"filename": "v1/SKILL.md", "content": "# SQL 规范 v2\n", "charCount": 12}
    ]

    # 恢复会删掉快照里没有的文件；恢复前的内容也留快照，所以恢复本身能撤销
    assert (
        client.put(
            base, json={"agentId": agent, "filename": "notes/extra.md", "content": "# 临时"}
        ).status_code
        == 200
    )
    restored = client.post(f"{base}/restore/{versions[0]['versionId']}", params={"agentId": agent})
    assert restored.status_code == 200, restored.text
    assert {f["filename"]: f["content"] for f in restored.json()["files"]} == {
        "v1/SKILL.md": "# SQL 规范 v2\n"
    }
    assert len(history()) == 4

    # 删除前也留快照，删掉后仍能按历史恢复
    assert client.delete(base, params={"agentId": agent}).status_code == 200
    assert not (tmp_path / agent / "skills" / "sql-standards").exists()
    again = client.post(f"{base}/restore/{versions[0]['versionId']}", params={"agentId": agent})
    assert again.status_code == 200, again.text
    assert again.json()["files"][0]["content"] == "# SQL 规范 v2\n"

    # 历史接口只认合法的技能标识、版本号与归属智能体
    assert client.get(f"{history_url}/..evil", params={"agentId": agent}).status_code == 400
    unknown = client.get("/api/v1/ai/skills/..evil/history", params={"agentId": agent})
    assert unknown.status_code == 400
    assert client.get(history_url, params={"agentId": "nope"}).status_code == 400

    events = client.get(
        "/api/v1/audit-events",
        params={"object_type": "ai_skill", "object_id": f"{agent}/sql-standards"},
    ).json()
    actions = [event["action"] for event in events]
    assert actions.count("save") == 5
    assert actions.count("restore") == 2
    assert actions.count("delete") == 1


def test_shared_skill_only_lives_under_shared_or_prototype_agent(client, tmp_path, monkeypatch):
    monkeypatch.setattr(ai_skills.paths, "AGENT_CODE_DIR", tmp_path)
    monkeypatch.setattr(ai_skills, "SKILLS_STATE_PATH", tmp_path / "skills-state.json")
    monkeypatch.setattr(ai_skill_history, "HISTORY_DIR", tmp_path / "skill-history")

    rejected = client.put(
        "/api/v1/ai/skills/_shared",
        json={"agentId": "requirement-agent", "filename": "rules.md", "content": "# x"},
    )
    assert rejected.status_code == 400
    assert "系统共享规范" in rejected.text
    assert not (tmp_path / "requirement-agent" / "skills" / "_shared").exists()

    allowed = client.put(
        "/api/v1/ai/skills/_shared",
        json={"agentId": "prototype-agent", "filename": "rules.md", "content": "# x"},
    )
    assert allowed.status_code == 200, allowed.text


def test_guard_rules_read_update_and_reset(client, bd_client, tmp_path, monkeypatch):
    override = tmp_path / "guard-rules.json"
    monkeypatch.setattr(guard_rules, "OVERRIDE_PATH", override)

    items = {item["key"]: item for item in client.get("/api/v1/ai/guard-rules").json()["items"]}
    assert items["estimate.featureHours"]["value"] == {"min": 4, "max": 80}
    assert items["estimate.featureHours"]["default"] == {"min": 4, "max": 80}
    assert items["wordlists.currency"]["type"] == "list"

    saved = client.put(
        "/api/v1/ai/guard-rules", json={"values": {"estimate.featureHours": {"min": 8, "max": 40}}}
    )
    assert saved.status_code == 200, saved.text
    assert json.loads(override.read_text(encoding="utf-8")) == {
        "estimate.featureHours": {"min": 8, "max": 40}
    }

    # 校验不过不落盘
    for values in (
        {"estimate.featureHours": {"min": 40, "max": 8}},
        {"estimate.featureHours": 12},
        {"nope": 1},
    ):
        bad = client.put("/api/v1/ai/guard-rules", json={"values": values})
        assert bad.status_code == 400, bad.text
    assert json.loads(override.read_text(encoding="utf-8")) == {
        "estimate.featureHours": {"min": 8, "max": 40}
    }
    assert client.put("/api/v1/ai/guard-rules", json={"values": []}).status_code == 400

    # 改回默认值后覆盖文件里不再保留这一项
    reset = client.put(
        "/api/v1/ai/guard-rules", json={"values": {"estimate.featureHours": {"min": 4, "max": 80}}}
    )
    assert reset.status_code == 200
    assert json.loads(override.read_text(encoding="utf-8")) == {}

    assert bd_client.get("/api/v1/ai/guard-rules").status_code == 403
    assert bd_client.put("/api/v1/ai/guard-rules", json={"values": {}}).status_code == 403


def test_skill_owner_options_include_shared_and_all_agents(client, tmp_path, monkeypatch):
    _skills_fixture(tmp_path, monkeypatch)
    response = client.get("/api/v1/ai/skills")
    assert response.status_code == 200, response.text
    ids = [item["id"] for item in response.json()["agents"]]
    assert ids == [
        "shared",
        "requirement-agent",
        "prototype-agent",
        "prototype-mobile-agent",
        "prototype-admin-agent",
        "prototype-screen-agent",
        "growth-agent",
        "closure-review-agent",
        "estimate-agent",
        "requirement-document-agent",
    ]


def test_skills_crud_toggle_and_shared_protection(client, tmp_path, monkeypatch):
    state_path = _skills_fixture(tmp_path, monkeypatch)

    # 1. 新建技能必须显式选归属智能体，默认不共享
    missing = client.put(
        "/api/v1/ai/skills/sql-standards",
        json={
            "filename": "SKILL.md",
            "content": "# SQL 与数据建模规范\n所有表必须带 tenant_id。",
        },
    )
    assert missing.status_code == 400
    assert "归属智能体" in missing.text

    created = client.put(
        "/api/v1/ai/skills/sql-standards",
        json={
            "agentId": "requirement-agent",
            "filename": "SKILL.md",
            "content": "# SQL 与数据建模规范\n所有表必须带 tenant_id。",
            "enabled": True,
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["id"] == "sql-standards"
    assert body["agentId"] == "requirement-agent"
    assert body["enabled"] is True
    assert len(body["files"]) == 1
    assert (tmp_path / "requirement-agent" / "skills" / "sql-standards" / "SKILL.md").exists()
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "requirement-agent": {"sql-standards": True}
    }

    # 2. 停用只改归属智能体的开关
    toggled = client.put(
        "/api/v1/ai/skills/sql-standards",
        json={"enabled": False},
    )
    assert toggled.status_code == 200
    assert toggled.json()["enabled"] is False
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "requirement-agent": {"sql-standards": False}
    }

    # 3. 内置视觉技能归原型智能体，同样可在自己的名下停用
    ui = client.put("/api/v1/ai/skills/ui-admin", json={"enabled": False})
    assert ui.status_code == 200, ui.text
    assert ui.json()["agentId"] == "prototype-agent"
    assert ui.json()["enabled"] is False

    # 4. _shared 不可删除；已有技能不能改归属
    del_shared = client.delete("/api/v1/ai/skills/_shared")
    assert del_shared.status_code == 400
    moved = client.put(
        "/api/v1/ai/skills/sql-standards",
        json={"agentId": "growth-agent", "enabled": True},
    )
    assert moved.status_code == 400

    # 5. 删除自定义技能
    deleted = client.delete(
        "/api/v1/ai/skills/sql-standards", params={"agentId": "requirement-agent"}
    )
    assert deleted.status_code == 200
    assert not (tmp_path / "requirement-agent" / "skills" / "sql-standards").exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert "sql-standards" not in state.get("requirement-agent", {})


def test_skill_switch_is_per_agent(client, tmp_path, monkeypatch):
    state_path = _skills_fixture(tmp_path, monkeypatch)
    for agent_id in ("requirement-agent", "growth-agent"):
        _write_skill(tmp_path / agent_id / "skills", "sql-standards", "SQL 规范")
    # 旧版全局停用：迁到 shared，对还没有自己开关的智能体继续生效
    state_path.write_text(json.dumps({"sql-standards": False}), encoding="utf-8")

    assert _skill_by_id(client, "sql-standards", "requirement-agent")["enabled"] is False
    assert _skill_by_id(client, "sql-standards", "growth-agent")["enabled"] is False

    # 同名技能无法判断归属时，必须显式指定 agentId
    ambiguous = client.put("/api/v1/ai/skills/sql-standards", json={"enabled": True})
    assert ambiguous.status_code == 400
    assert "agentId" in ambiguous.text

    # 给需求智能体单独启用，成长智能体仍沿用旧全局开关
    enabled = client.put(
        "/api/v1/ai/skills/sql-standards",
        json={"agentId": "requirement-agent", "enabled": True},
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["enabled"] is True
    assert _skill_by_id(client, "sql-standards", "growth-agent")["enabled"] is False
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "shared": {"sql-standards": False},
        "requirement-agent": {"sql-standards": True},
    }


def test_legacy_gov_toggle_still_disables_renamed_skill(client, tmp_path, monkeypatch):
    """旧 skills-state.json 里的 gov-* 停用开关必须继续生效，不能静默重启技能。"""
    state_path = _skills_fixture(tmp_path, monkeypatch)
    state_path.write_text(
        json.dumps({"gov-admin": False, "gov-mobile": False}),
        encoding="utf-8",
    )

    ui_admin = _skill_by_id(client, "ui-admin")
    assert ui_admin["agentId"] == "prototype-agent"
    assert ui_admin["enabled"] is False
    assert _skill_by_id(client, "ui-mobile")["enabled"] is False
    response = client.get("/api/v1/ai/skills")
    assert all(not item["id"].startswith("gov-") for item in response.json()["items"])


def test_new_skill_key_wins_over_legacy_gov_key(client, tmp_path, monkeypatch):
    """新旧配置并存时以 ui-* 为准，避免旧开关覆盖用户当前选择。"""
    state_path = _skills_fixture(tmp_path, monkeypatch)

    state_path.write_text(json.dumps({"gov-admin": False, "ui-admin": True}), encoding="utf-8")
    assert _skill_by_id(client, "ui-admin")["enabled"] is True

    state_path.write_text(json.dumps({"gov-admin": True, "ui-admin": False}), encoding="utf-8")
    assert _skill_by_id(client, "ui-admin")["enabled"] is False


def test_saving_legacy_skill_id_writes_only_canonical_name(client, tmp_path, monkeypatch):
    """API 读取兼容旧 id，但落盘的启用状态只写 ui-* 规范名（按智能体分桶）。"""
    state_path = _skills_fixture(tmp_path, monkeypatch)

    saved = client.put("/api/v1/ai/skills/gov-admin", json={"enabled": False})
    assert saved.status_code == 200, saved.text
    assert saved.json()["id"] == "ui-admin"
    assert saved.json()["agentId"] == "prototype-agent"
    assert saved.json()["enabled"] is False
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "prototype-agent": {"ui-admin": False}
    }

    reenabled = client.put("/api/v1/ai/skills/ui-admin", json={"enabled": True})
    assert reenabled.status_code == 200, reenabled.text
    assert json.loads(state_path.read_text(encoding="utf-8")) == {
        "prototype-agent": {"ui-admin": True}
    }
