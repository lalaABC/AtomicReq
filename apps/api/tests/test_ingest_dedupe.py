from app.cli.ingest_corpus import ingest
from app.core.db import engine
from app.models import SourceBlob, SourceDocument
from openpyxl import Workbook
from sqlmodel import Session, select


def _write_xlsx(path, rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "功能清单"
    for row in rows:
        sheet.append(row)
    workbook.save(str(path))


def test_ingest_dedupes_identical_content_across_paths(tmp_path):
    rows = [["模块", "功能", "工时"], ["订单", "退款", "8"]]
    _write_xlsx(tmp_path / "2026项目报价" / "a" / "quote.xlsx", rows)
    _write_xlsx(tmp_path / "2026项目报价" / "b" / "copy.xlsx", rows)

    first = ingest(tmp_path, limit=10)
    assert first["files_parsed"] == 1
    assert first["skipped_existing"] == 1

    second = ingest(tmp_path, limit=10)
    assert second["files_parsed"] == 0
    assert second["skipped_existing"] == 2

    with Session(engine) as session:
        blobs = session.exec(select(SourceBlob)).all()
        documents = session.exec(select(SourceDocument)).all()
    assert len(blobs) == 1
    assert len(documents) == 1
    assert documents[0].blob_id == blobs[0].id
    assert documents[0].sha256 == blobs[0].sha256
