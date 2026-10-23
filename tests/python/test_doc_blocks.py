"""D-228: the generated blocks in the Overview and Model and Assumptions match their records (pipeline/doc_blocks.py)."""

from pipeline import doc_blocks


def test_generated_blocks_are_current():
    c = doc_blocks.ctx()
    for path in doc_blocks.BLOCKS:
        assert doc_blocks.render(path, c) == path.read_text(), f"{path.name}: run uv run --frozen python -m pipeline.doc_blocks"


def test_retrocast_block_names_every_case_and_portland_outside():
    text = doc_blocks.MA.read_text()
    block = text[text.index("<!-- gen:ma_retrocasts start -->"):text.index("<!-- gen:ma_retrocasts end -->")]
    for name in doc_blocks.CASE_NAMES.values():
        assert name in block, name
    for name in doc_blocks.CASE_NAMES.values():
        entry = block[block.index(name + ": central estimate"):]
        entry = entry[:entry.index("range)") + len("range)")]
        assert ("outside its range" in entry) == (name == "Portland Residential Infill Project"), entry


def test_every_overview_figure_from_a_published_run_is_generated():
    """D-270: a hand-typed run figure (the NH TOD range was one) is rewritten from its run; other sources are left alone."""
    import re
    from pipeline import doc_blocks as B
    c = B.ctx()
    text = B.OVERVIEW.read_text()
    m = next(x for x in B.ANCHOR.finditer(text) if x["src"] == "nh" and x["rule"] == "int")
    stale = text[:m.start("text")] + "999,999" + text[m.end("text"):]
    assert B.overview_run_figures(stale, c) == B.overview_run_figures(text, c) == text
    assert sum(1 for x in B.ANCHOR.finditer(text) if x["src"] in B.RUN_SOURCES) >= 70
    other = next(x for x in B.ANCHOR.finditer(text) if x["src"] not in B.RUN_SOURCES)
    assert B.overview_run_figures(text[:other.start("text")] + "X" + text[other.end("text"):], c).count(">X</span>") == 1
