import os
from pathlib import Path

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlmodel import Session, select

_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def _test_database_url() -> str:
    """测试库连接串只从配置读：环境变量优先，其次 apps/api/.env，不再硬编码凭据。"""
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        url = (dotenv_values(_ENV_FILE).get("TEST_DATABASE_URL") or "").strip()
    if not url:
        raise SystemExit(
            "未配置测试库连接串：请在 apps/api/.env 里设置 TEST_DATABASE_URL"
            "（必须是独立于应用主库的库名，例如 atomicreq_test）。"
        )
    return url


TEST_DATABASE_URL = _test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["AUTH_MODE"] = "jwt"
os.environ["SECRET_KEY"] = "test-secret-key-with-at-least-32-bytes"
# 测试超管凭据与真实配置彻底解耦：不读 .env，也不依赖 config.py 的默认值。
# 测试库每次 drop_all + create_all 后由启动流程按这两个值 seed 出超管。
TEST_SUPERUSER_EMAIL = "admin@test.local"
TEST_SUPERUSER_PASSWORD = "test-superuser-pass"
os.environ["FIRST_SUPERUSER"] = TEST_SUPERUSER_EMAIL
os.environ["FIRST_SUPERUSER_PASSWORD"] = TEST_SUPERUSER_PASSWORD


def _assert_test_database(url: str) -> None:
    """拒绝空库名和应用主库名，防止测试清空真实数据。"""
    from app.core.config import Settings

    database = make_url(url).database
    if not database or not database.strip():
        raise RuntimeError(
            "TEST_DATABASE_URL 没有指定库名（URL 以 / 结尾或缺少路径段）。"
            "libpq 在库名为空时会回退到与登录用户同名的默认库，很可能就是应用主库，"
            "测试会在该库上 drop_all + create_all 清空真实数据。"
            "请显式写出独立的测试库名，例如 .../atomicreq_test。"
        )
    primary_database = make_url(Settings.model_fields["DATABASE_URL"].default).database
    if database == primary_database:
        raise RuntimeError(
            f"TEST_DATABASE_URL 指向了应用主库 {primary_database!r}，"
            "测试会在该库上 drop_all + create_all 清空真实数据。请改用独立的临时测试库。"
        )


try:
    _assert_test_database(TEST_DATABASE_URL)
except RuntimeError as exc:
    # 必须在任何 app.* 导入（会创建 engine、可能碰库）之前拦截。
    pytest.exit(f"测试库护栏: {exc}", returncode=1)
import app.models  # noqa: E402,F401
from app.core.db import create_all, drop_all, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AppUser, Tenant  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database():
    drop_all()
    create_all()
    yield


@pytest.fixture(autouse=True)
def isolated_data_root(tmp_path, monkeypatch):
    """产物数据根统一指向临时目录，测试绝不写工作树里的 data/。"""
    from app.prototype import paths

    root = tmp_path / "data-root"
    root.mkdir()
    monkeypatch.setattr(paths, "DATA_ROOT", root)


def _login(test_client: TestClient, email: str, password: str) -> None:
    response = test_client.post(
        "/api/v1/auth/login",
        json={"tenant_code": "default", "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    test_client.headers.update({"Authorization": f"Bearer {token}"})


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        _login(test_client, TEST_SUPERUSER_EMAIL, TEST_SUPERUSER_PASSWORD)
        yield test_client


@pytest.fixture
def bd_client():
    with TestClient(app) as test_client:
        with Session(engine) as session:
            tenant = session.exec(select(Tenant).where(Tenant.code == "default")).first()
            assert tenant is not None
            session.add(
                AppUser(
                    tenant_id=tenant.id,
                    email="bd@test.local",
                    display_name="BD Tester",
                    hashed_password=hash_password("bd123"),
                    role="bd",
                )
            )
            session.commit()
        _login(test_client, "bd@test.local", "bd123")
        yield test_client


@pytest.fixture
def atom_payload():
    return {
        "code": "REQ-TEST-REFUND",
        "name": "订单退款",
        "aliases": ["退款", "售后"],
        "module_path": "电商/订单/售后",
        "domain": "电商",
        "statement": "已支付订单在未发货前，买家可发起全额退款。",
        "scope": {"terminals": ["小程序"], "roles": ["买家"]},
        "rules": ["仅未发货订单可退"],
        "exclusions": ["已发货走售后"],
        "estimate": {"product": 2, "design": 1, "frontend": 4, "backend": 8, "test": 4},
        "acceptance": [
            {
                "scenario": "未发货退款成功",
                "given": "订单已支付未发货",
                "when": "买家提交退款",
                "then": "订单变为已退款",
                "category": "main",
            },
            {
                "scenario": "已发货退款被拦截",
                "given": "订单已发货",
                "when": "买家提交退款",
                "then": "系统拒绝并提示售后",
                "category": "exception",
            },
        ],
    }
