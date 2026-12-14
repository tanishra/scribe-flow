import pytest

from app.nodes.reducer import ReducerNode
from app.schemas.models import Plan, SEOData
from app.services import storage_service
from tests.fakes import SequentialIds


class FakeSEOLLM:
    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, messages):
        return SEOData(meta_description="meta", keywords="one, two")


def _plan(title: str = "Same Title") -> Plan:
    return Plan(
        blog_title=title,
        reasoning="reason",
        audience="readers",
        tone="Professional",
        blog_kind="explainer",
        constraints=[],
        tasks=[],
    )


@pytest.mark.asyncio
async def test_same_title_does_not_collide_across_jobs(monkeypatch, tmp_path):
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")

    node = ReducerNode(FakeSEOLLM(), SequentialIds())

    for job_id in ("job-one", "job-two"):
        result = await node.finalize_blog(
            {
                "user_id": 9,
                "job_id": job_id,
                "plan": _plan(),
                "sections": [(1, f"## Section for {job_id}\n\nBody.")],
                "image_results": [],
            }
        )
        assert result["seo"]["meta_description"] == "meta"

    first = storage_service.read_blog(9, "job-one")
    second = storage_service.read_blog(9, "job-two")

    assert first is not None and "Section for job-one" in first
    assert second is not None and "Section for job-two" in second
    assert first != second
