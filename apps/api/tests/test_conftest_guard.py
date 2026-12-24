"""测试 conftest 的主库护栏：空库名、主库名抛错，正常临时库名通过。"""

import pytest
from tests.conftest import _assert_test_database


def test_guard_rejects_empty_database_name() -> None:
    # URL 以 / 结尾，没有库名段 —— libpq 会回退到与用户同名的默认库（可能是主库）。
    with pytest.raises(RuntimeError, match="没有指定库名"):
        _assert_test_database("postgresql+psycopg://user:pass@127.0.0.1:5434/")


def test_guard_rejects_primary_database_name() -> None:
    # 库名等于 app.core.config.Settings 的 DATABASE_URL 默认值，即应用主库。
    with pytest.raises(RuntimeError, match="应用主库"):
        _assert_test_database("postgresql+psycopg://user:pass@127.0.0.1:5434/atomicreq")


def test_guard_accepts_normal_temp_database() -> None:
    # 独立的临时测试库名，应当通过。
    _assert_test_database("postgresql+psycopg://user:pass@127.0.0.1:5434/atomicreq_test_tmp")
