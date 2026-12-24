from app.core.actor import Actor
from app.core.db import engine
from app.models import Atom, AtomVersion, CompositionTemplate, Tenant
from app.services import catalog_service
from sqlmodel import Session, select


def test_catalog_export_import_roundtrip(client, atom_payload):
    family = client.post(
        "/api/v1/families",
        json={"code": "FAM-CATALOG", "name": "目录测试", "module_path": "测试/目录"},
    )
    assert family.status_code == 200, family.text

    created = client.post("/api/v1/atoms", json={**atom_payload, "family_id": family.json()["id"]})
    assert created.status_code == 200, created.text
    atom = created.json()
    version_v1 = atom["current_version"]["id"]
    assert client.post(f"/api/v1/atoms/versions/{version_v1}/publish").status_code == 200

    v2 = client.post(
        f"/api/v1/atoms/{atom['id']}/versions",
        json={
            "semver": "1.1.0",
            "statement": "目录测试第二版",
            "scope": atom["scope"],
            "content": atom["content"],
            "rules": atom["rules"],
            "exclusions": atom["exclusions"],
            "estimate": atom["current_version"]["estimate"],
            "acceptance": atom["acceptance_criteria"],
        },
    )
    assert v2.status_code == 200, v2.text

    template = client.post(
        "/api/v1/composition-templates",
        json={
            "code": "TPL-CATALOG",
            "name": "目录模板",
            "items": [
                {
                    "atom_version_id": version_v1,
                    "group_key": "main",
                    "group_type": "required",
                }
            ],
        },
    )
    assert template.status_code == 200, template.text

    with Session(engine) as session:
        source_tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
        assert source_tenant is not None
        bundle = catalog_service.export_catalog(session, source_tenant.id)
        assert bundle["schema"] == catalog_service.SCHEMA
        assert len(bundle["atoms"]) == 1

        target_tenant = Tenant(code="tenant-catalog", name="目录租户")
        session.add(target_tenant)
        session.commit()
        session.refresh(target_tenant)
        actor = Actor(user_id="catalog-test", tenant_id=target_tenant.id, role="admin")
        summary = catalog_service.import_catalog(session, actor, bundle)
        assert summary["atoms_created"] == 1
        assert summary["versions_created"] == 1
        assert summary["templates_created"] == 1
        assert summary["publish_errors"] == []

        atoms = session.exec(select(Atom).where(Atom.tenant_id == target_tenant.id)).all()
        assert len(atoms) == 1
        versions = session.exec(select(AtomVersion).where(AtomVersion.atom_id == atoms[0].id)).all()
        assert {version.semver for version in versions} == {"0.1.0", "1.1.0"}
        templates = session.exec(
            select(CompositionTemplate).where(CompositionTemplate.tenant_id == target_tenant.id)
        ).all()
        assert [item.code for item in templates] == ["TPL-CATALOG"]
