from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from app.core.actor import Actor
from app.core.errors import not_found
from app.models import (
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    Project,
    ProjectRequirement,
)
from app.services import audit_service, project_service
from app.services.common import canonical_hash
from app.services.doc_assembly import (
    _assemble_sections,
    _document_metadata,
    _document_source,
    _quote_observations,
)
from app.services.doc_service_render import render_markdown
from app.services.doc_templates import DEFAULT_TEMPLATES


def ensure_templates(session: Session, tenant_id: str) -> None:
    for item in DEFAULT_TEMPLATES:
        if session.exec(
            select(DocumentTemplate).where(
                DocumentTemplate.tenant_id == tenant_id,
                DocumentTemplate.key == item["key"],
            )
        ).first():
            continue
        session.add(
            DocumentTemplate(
                tenant_id=tenant_id,
                key=item["key"],
                name=item["name"],
                kind=item["kind"],
                sections=item["sections"],
            )
        )
    session.commit()


def assemble(
    session: Session,
    actor: Actor,
    project_id: str,
    *,
    template_key: str = "requirement_spec",
    baseline_id: str | None = None,
    content_version: str = "1.0.0",
) -> DocumentVersion:
    project = project_service.require_project_access(session, project_id, actor)
    ensure_templates(session, actor.tenant_id)
    template = session.exec(
        select(DocumentTemplate).where(
            col(DocumentTemplate.tenant_id) == actor.tenant_id,
            col(DocumentTemplate.key) == template_key,
        )
    ).first()
    if template is None:
        raise not_found("document_template", template_key)
    requirement_spec = template.kind == "requirement_spec"
    baseline, snapshot, revision, approved_hash = _document_source(
        session, actor, project, baseline_id, requirement_spec=requirement_spec
    )
    requirements = (
        []
        if snapshot is not None
        else session.exec(
            select(ProjectRequirement)
            .where(
                col(ProjectRequirement.project_id) == project_id,
                col(ProjectRequirement.tenant_id) == actor.tenant_id,
            )
            .order_by(col(ProjectRequirement.code))
        ).all()
    )

    sections, refs = _assemble_sections(session, requirements, snapshot)
    quote_observations = _quote_observations(session, actor, project_id, template, snapshot)

    rendered = {
        "schema": "atomicreq.document.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "template": {"key": template.key, "name": template.name, "kind": template.kind},
        **_document_metadata(session, actor, project, snapshot, requirement_spec=requirement_spec),
        "baseline": (
            {"id": baseline.id, "kind": baseline.kind, "version": baseline.version}
            if baseline
            else None
        ),
        "sections": sections,
        "quote_observations": quote_observations,
    }
    if approved_hash:
        rendered["approved_hash"] = approved_hash
    if requirement_spec:
        from app.services.ai_document_archive import write_archive

        rendered["revision"] = revision
        write_archive(rendered, session, actor, project_id)
    markdown = render_markdown(rendered)
    manifest = DocumentManifest(
        tenant_id=actor.tenant_id,
        project_id=project_id,
        template_id=template.id,
        baseline_id=rendered["baseline"]["id"] if rendered["baseline"] else None,
        refs=refs,
        status="assembled",
    )
    session.add(manifest)
    session.flush()
    doc_version = DocumentVersion(
        tenant_id=actor.tenant_id,
        manifest_id=manifest.id,
        content_version=content_version,
        rendered=rendered,
        markdown=markdown,
        content_hash=canonical_hash(rendered),
        status="draft",
    )
    session.add(doc_version)
    audit_service.record(
        session,
        actor,
        object_type="document_version",
        object_id=doc_version.id,
        action="assembled",
        after={
            "project_id": project_id,
            "template": template.key,
            "content_version": content_version,
            "hash": doc_version.content_hash,
        },
    )
    session.commit()
    session.refresh(doc_version)
    return doc_version


def assembly_result(version: DocumentVersion) -> dict[str, Any]:
    return version.model_dump(
        include={"id", "manifest_id", "content_version", "content_hash", "status", "markdown"}
    )


def get_document(session: Session, document_version_id: str, actor: Actor) -> dict[str, Any]:
    doc_version = session.get(DocumentVersion, document_version_id)
    if doc_version is None or doc_version.tenant_id != actor.tenant_id:
        raise not_found("document_version", document_version_id)
    manifest = session.get(DocumentManifest, doc_version.manifest_id)
    template = session.get(DocumentTemplate, manifest.template_id) if manifest else None
    project = session.get(Project, manifest.project_id) if manifest else None
    if manifest is None or manifest.tenant_id != actor.tenant_id or project is None:
        raise not_found("document_context", document_version_id)
    project_service.require_project_access(session, project.id, actor)
    return {
        "id": doc_version.id,
        "manifest_id": doc_version.manifest_id,
        "content_version": doc_version.content_version,
        "content_hash": doc_version.content_hash,
        "status": doc_version.status,
        "markdown": doc_version.markdown,
        "rendered": doc_version.rendered,
        "manifest": (
            {"id": manifest.id, "refs": manifest.refs, "status": manifest.status}
            if manifest
            else None
        ),
        "template": (
            {"key": template.key, "name": template.name, "kind": template.kind}
            if template
            else None
        ),
        "project": (
            {"id": project.id, "code": project.code, "name": project.name} if project else None
        ),
    }
