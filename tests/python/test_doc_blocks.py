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
