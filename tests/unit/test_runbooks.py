from pathlib import Path

REQUIRED = {
    "stuck-jobs.md",
    "provider-outage.md",
    "payment-mismatch.md",
    "storage-full.md",
    "database-restore.md",
    "queue-backlog.md",
    "publishing-failure.md",
}


def test_required_runbooks_exist_and_have_core_sections() -> None:
    root = Path("docs/runbooks")
    for name in REQUIRED:
        text = (root / name).read_text()
        for heading in ("## Symptoms", "## Checks", "## Actions"):
            assert heading in text, f"{name} is missing {heading}"


def test_runbook_index_links_every_required_runbook() -> None:
    index = Path("docs/runbooks/README.md").read_text()
    for name in REQUIRED:
        assert f"]({name})" in index


def test_dr_plan_defines_rto_and_rpo() -> None:
    text = Path("docs/dr.md").read_text()
    assert "RTO" in text
    assert "RPO" in text
    assert "restore drill" in text.lower()
