from app.services.content_safety import sanitize_html


def test_scripts_and_event_handlers_are_removed():
    dirty = (
        '<p>hello</p><script>alert(1)</script>'
        '<img src="/api/v1/assets/job/file.png" onerror="alert(2)">'
    )
    clean = sanitize_html(dirty)
    assert "<script" not in clean
    assert "onerror" not in clean
    assert '<img src="/api/v1/assets/job/file.png"' in clean


def test_javascript_urls_are_removed():
    clean = sanitize_html('<a href="javascript:alert(1)">click</a>')
    assert "javascript:" not in clean
    assert "href" not in clean


def test_safe_markdown_html_survives():
    clean = sanitize_html(
        '<h2>Title</h2><p><strong>bold</strong></p>'
        '<table><tbody><tr><td>cell</td></tr></tbody></table>'
        '<a href="https://example.com">link</a>'
    )
    assert "<h2>Title</h2>" in clean
    assert "<strong>bold</strong>" in clean
    assert "<table>" in clean
    assert 'href="https://example.com"' in clean
    assert 'rel="noopener noreferrer"' in clean
