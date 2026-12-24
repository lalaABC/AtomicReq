from contextlib import contextmanager

from app.core.db import engine
from app.core.security import hash_password
from app.main import app
from app.models import (
    AppUser,
    AuditEvent,
    Baseline,
    CandidateRequirement,
    DocumentManifest,
    DocumentTemplate,
    DocumentVersion,
    ExportJob,
    Project,
    Tenant,
)
from fastapi.testclient import TestClient
from sqlmodel import Session, select

PASSWORD = "ar-io420-scope"


def _user(session: Session, tenant: Tenant, email: str, role: str) -> AppUser:
    user = AppUser(
        tenant_id=tenant.id,
        email=email,
        display_name=email.split("@")[0],
        hashed_password=hash_password(PASSWORD),
        role=role,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _project(session: Session, tenant: Tenant, code: str, owner_id: str) -> Project:
    project = Project(
        tenant_id=tenant.id,
        code=code,
        name=code,
        owner_id=owner_id,
        created_by=owner_id,
        department="scope-test",
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@contextmanager
def _as_user(email: str):
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"tenant_code": "default", "email": email, "password": PASSWORD},
        )
        assert response.status_code == 200, response.text
        client.headers.update({"Authorization": f"Bearer {response.json()['access_token']}"})
        yield client


def test_ar_io420_candidate_scope_and_rejected_mutations_are_side_effect_free(
    clean_database, client
):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        actor = _user(session, tenant, "ar-io420-bd@test.local", "bd")
        own = _project(session, tenant, "AR-IO420-OWN", actor.id)
        other = _project(session, tenant, "AR-IO420-OTHER", "usr_admin")
        own_candidate = CandidateRequirement(
            tenant_id=tenant.id,
            project_id=own.id,
            raw_text="own candidate",
            statement="own candidate",
        )
        other_candidate = CandidateRequirement(
            tenant_id=tenant.id,
            project_id=other.id,
            raw_text="other candidate",
            statement="other candidate",
        )
        session.add(own_candidate)
        session.add(other_candidate)
        session.commit()
        session.refresh(own_candidate)
        session.refresh(other_candidate)
        own_id, other_id = own_candidate.id, other_candidate.id

    with _as_user("ar-io420-bd@test.local") as client:
        visible = client.get("/api/v1/candidates")
        assert visible.status_code == 200, visible.text
        assert {row["id"] for row in visible.json()["items"]} == {own_id}

        before = None
        with Session(engine) as session:
            candidate = session.get(CandidateRequirement, other_id)
            assert candidate is not None
            before = (candidate.review_status, candidate.matched_atom_id)
            atom_count = len(session.exec(select(AuditEvent)).all())

        for path, payload in (
            (f"/api/v1/candidates/{other_id}/reject", {"note": "cross project"}),
            (
                f"/api/v1/candidates/{other_id}/accept",
                {"code": "AR-IO420-X", "name": "越项目候选"},
            ),
        ):
            response = client.post(path, json=payload)
            assert response.status_code == 404, response.text

        with Session(engine) as session:
            candidate = session.get(CandidateRequirement, other_id)
            assert candidate is not None
            assert (candidate.review_status, candidate.matched_atom_id) == before
            assert len(session.exec(select(AuditEvent)).all()) == atom_count


def test_ar_io420_document_scope_blocks_read_export_and_export_job_creation(clean_database, client):
    with Session(engine) as session:
        tenant = session.exec(select(Tenant).where(Tenant.code == "default")).one()
        actor = _user(session, tenant, "ar-io420-doc@test.local", "bd")
        own = _project(session, tenant, "AR-IO420-DOC-OWN", actor.id)
        other = _project(session, tenant, "AR-IO420-DOC-OTHER", "usr_admin")
        baseline = Baseline(
            tenant_id=tenant.id,
            project_id=other.id,
            kind="Q",
            version="1.0.0",
            snapshot={"secret": "other-project"},
            content_hash="ar-io420-baseline",
        )
        session.add(baseline)
        session.flush()
        template = DocumentTemplate(
            tenant_id=tenant.id,
            key="ar-io420-template",
            name="AR-IO420 template",
            sections=[],
        )
        session.add(template)
        session.flush()
        manifest = DocumentManifest(
            tenant_id=tenant.id,
            project_id=other.id,
            template_id=template.id,
            refs=[],
        )
        session.add(manifest)
        session.flush()
        version = DocumentVersion(
            tenant_id=tenant.id,
            manifest_id=manifest.id,
            content_version="1.0.0",
            rendered={},
            content_hash="ar-io420",
        )
        session.add(version)
        session.commit()
        session.refresh(version)
        version_id, baseline_id, own_id = version.id, baseline.id, own.id

    with _as_user("ar-io420-doc@test.local") as client:
        with Session(engine) as session:
            manifest_count = len(session.exec(select(DocumentManifest)).all())
        response = client.post(
            f"/api/v1/projects/{own_id}/documents/assemble",
            json={"template_key": "requirement_spec", "baseline_id": baseline_id},
        )
        assert response.status_code == 404, response.text
        with Session(engine) as session:
            assert len(session.exec(select(DocumentManifest)).all()) == manifest_count

        for method, path, payload in (
            ("get", f"/api/v1/documents/{version_id}", None),
            ("get", f"/api/v1/documents/{version_id}/exports", None),
            ("post", f"/api/v1/documents/{version_id}/export", {"format": "docx"}),
        ):
            response = (
                getattr(client, method)(path, json=payload)
                if payload
                else getattr(client, method)(path)
            )
            assert response.status_code == 404, response.text

    with Session(engine) as session:
        assert (
            session.exec(select(ExportJob).where(ExportJob.document_version_id == version_id)).all()
            == []
        )
