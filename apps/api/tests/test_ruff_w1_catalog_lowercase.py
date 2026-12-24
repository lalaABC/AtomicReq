"""目录导入的契约：依赖的 target_version_id 必须按导入包里的原始 code 解析。

Atom 落库时 code 会被大写，导入包的 code 可能是小写；若用大写后的 Atom.code
反查版本映射会查不到，导致依赖丢失 target_version_id。
"""

from app.core.actor import Actor
from app.core.db import engine
from app.models import AtomDependency, Tenant
from app.services import catalog_service
from sqlmodel import Session, select


def test_import_dependency_keeps_target_version_for_lowercase_codes():
    with Session(engine) as session:
        tenant = Tenant(code="tenant-lower-catalog", name="小写目录租户")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
        actor = Actor(user_id="lower-catalog-test", tenant_id=tenant.id, role="admin")

        bundle = {
            "schema": catalog_service.SCHEMA,
            "families": [],
            "atoms": [
                {
                    "code": "lower-src",
                    "name": "小写源原子",
                    "versions": [
                        {
                            "semver": "1.0.0",
                            "statement": "源原子需求",
                            "dependencies": [
                                {
                                    "target_atom_code": "lower-tgt",
                                    "target_semver": "1.0.0",
                                    "type": "required",
                                }
                            ],
                        }
                    ],
                },
                {
                    "code": "lower-tgt",
                    "name": "小写目标原子",
                    "versions": [{"semver": "1.0.0", "statement": "目标原子需求"}],
                },
            ],
            "templates": [],
        }
        summary = catalog_service.import_catalog(session, actor, bundle)

        assert summary["dependencies_created"] == 1
        assert summary["errors"] == []
        dependencies = session.exec(select(AtomDependency)).all()
        assert len(dependencies) == 1
        assert dependencies[0].target_version_id is not None
