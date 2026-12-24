"""原始资料路径入库口径：相对 CORPUS_ROOT，且不能借 .. 跳出语料根。"""

from pathlib import Path

from app.prototype.paths import corpus_relative


def test_absolute_path_inside_corpus_becomes_relative(tmp_path):
    corpus = tmp_path / "语料"
    target = corpus / "客户资料" / "收款.xlsx"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x")
    assert corpus_relative(target, corpus) == "客户资料/收款.xlsx"


def test_absolute_path_outside_corpus_stays_absolute(tmp_path):
    corpus = tmp_path / "语料"
    corpus.mkdir()
    outside = tmp_path / "外部" / "报价.xlsx"
    outside.parent.mkdir()
    outside.write_bytes(b"x")
    assert corpus_relative(outside, corpus) == str(outside.resolve())


def test_relative_path_is_resolved_against_corpus_not_cwd(tmp_path):
    corpus = tmp_path / "语料"
    (corpus / "客户资料").mkdir(parents=True)
    assert corpus_relative("客户资料/收款.xlsx", corpus) == "客户资料/收款.xlsx"


def test_relative_path_escaping_corpus_is_not_treated_as_valid(tmp_path):
    corpus = tmp_path / "语料"
    corpus.mkdir()
    result = corpus_relative("../外部/报价.xlsx", corpus)
    assert Path(result).is_absolute()
    assert not Path(result).is_relative_to(corpus.resolve())
