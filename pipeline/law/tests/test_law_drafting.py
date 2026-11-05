"""The drafting knowledge base (PLAN-A, D-291) is exactly what pipeline/law/drafting_kb.py builds from the committed
sample fixtures, so the stored counts and quotes cannot drift from the rules and the fixtures."""

from pipeline.law import drafting_kb


def test_knowledge_base_matches_its_build():
    for name, body in drafting_kb.build().items():
        assert (drafting_kb.OUT / name).read_text() == body, f"{name}: rerun `uv run python -m pipeline.law.drafting_kb build`"


def test_patterns_need_no_python_only_syntax():
    """The TypeScript structure check re-runs every pattern with JavaScript regular expressions."""
    pats = []
    for r in drafting_kb.RULES + drafting_kb.LOCAL_RULES:
        pats += [r.get("pattern", ""), r.get("quote_pattern", "")] + [f["pattern"] for f in r.get("forms", [])]
        pats += [c["pattern"] for c in r.get("applies_to", {}).get("requires", [])]
    assert not [p for p in pats if "(?i)" in p or "(?P<" in p or "\\Z" in p]
