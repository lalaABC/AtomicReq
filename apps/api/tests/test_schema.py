import pytest
from app.core.db import engine
from app.models import SourceFragment
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session


def test_orphan_fragment_is_rejected():
    with Session(engine) as session:
        session.add(
            SourceFragment(
                document_id="doc_missing",
                locator_type="text_line",
                locator={"line": 1},
                raw_text="孤儿片段",
                hash="orphan-hash",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
