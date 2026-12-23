from app.utils.markdown import normalize_markdown


def test_normalize_markdown_splits_inline_headings() -> None:
    raw = "Intro paragraph. ### Primary Focus and Scope\nMore text. ## Layering the Stack\n\n```python\nprint('### inside code')\n```"
    out = normalize_markdown(raw)
    assert "Intro paragraph.\n\n### Primary Focus and Scope" in out
    assert "More text.\n\n## Layering the Stack" in out
    assert "print('### inside code')" in out
