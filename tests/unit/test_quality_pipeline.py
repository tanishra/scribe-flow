import pytest

from app.nodes.reducer.decide_images import DecideImages
from app.nodes.reducer.finalize_seo import FinalizeSeo
from app.nodes.worker import WorkerNode
from app.nodes.writer import WriteSections
from app.schemas.models import (
    ImageDecision,
    ImageDecisionList,
    Plan,
    SEOData,
    Task,
)
from app.services import generation_service, storage_service
from app.settings import get_settings
from tests.fakes import FakeLLM, SequentialIds


def _plan() -> Plan:
    return Plan(
        blog_title="Quality",
        reasoning="Reason",
        audience="engineers",
        tone="Technical",
        tasks=[
            Task(
                id=1,
                title="One",
                section_type="introduction",
                goal="First goal",
                bullets=["one", "two", "three"],
                target_words=120,
            ),
            Task(
                id=2,
                title="Two",
                section_type="conclusion",
                goal="Second goal",
                bullets=["one", "two", "three"],
                target_words=120,
                requires_citation=True,
            ),
        ],
    )


class CapturingWorker:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    async def __call__(self, payload: dict) -> dict:
        self.payloads.append(payload)
        return {"sections": [(payload["task"]["id"], f"Section {payload['task']['id']}")]}


@pytest.mark.asyncio
async def test_writer_passes_previous_ending_and_next_goal() -> None:
    worker = CapturingWorker()
    result = await WriteSections(worker)(  # type: ignore[arg-type]
        {
            "plan": _plan(),
            "topic": "Quality",
            "mode": "hybrid",
            "evidence": [],
        }
    )

    assert len(result["sections"]) == 2
    assert worker.payloads[0]["previous_ending"] == ""
    assert worker.payloads[0]["next_goal"] == "Second goal"
    assert worker.payloads[1]["previous_ending"] == "Section 1"
    assert worker.payloads[1]["next_goal"] == ""


@pytest.mark.asyncio
async def test_worker_prompt_has_context_and_style_guide() -> None:
    llm = FakeLLM(responses=["## One\n\nBody."])
    await WorkerNode(llm)(
        {
            "task": _plan().tasks[0].model_dump(),
            "plan": _plan().model_dump(),
            "topic": "Quality",
            "mode": "hybrid",
            "evidence": [],
            "previous_ending": "PREVIOUS ENDING",
            "next_goal": "NEXT GOAL",
        }
    )
    content = llm.calls[0][1].content
    assert "PREVIOUS ENDING" in content
    assert "NEXT GOAL" in content
    assert "Style guide" in content
    assert "Terminology" in content
    assert "requires_citation" in content


@pytest.mark.asyncio
async def test_image_strategist_reads_final_content(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "enable_url_liveness_check", False)
    monkeypatch.setattr(settings, "job_image_budget", 3)
    decision = ImageDecision(
        task_id=1,
        placeholder="[[IMAGE_1]]",
        filename="ignored.png",
        alt="diagram",
        caption="A diagram",
        prompt="draw the checkpoint flow",
    )
    llm = FakeLLM(structured={ImageDecisionList: ImageDecisionList(decisions=[decision])})
    content = "Final article body " + " ".join(["tail"] * 500)
    result = await DecideImages(llm, SequentialIds("img"))(
        {"plan": _plan(), "edited_md": content}
    )

    prompt = llm.calls[0][1].content
    assert "Final article" in prompt
    assert "tail" in prompt
    assert "Style guide" in result["image_specs"][0]["prompt"]


@pytest.mark.asyncio
async def test_seo_uses_full_article_and_builds_schema(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(storage_service, "BLOG_ROOT", tmp_path / "blogs")
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")
    seo = SEOData(
        meta_description="A quality article.",
        keywords="quality, tests",
        slug="quality-post",
        keyword_clusters=["quality", "testing"],
    )
    llm = FakeLLM(structured={SEOData: seo})
    body = "Long article body. " + " ".join(["tail"] * 800)
    result = await FinalizeSeo(
        llm,
        settings=get_settings(),
    )(
        {
            "plan": _plan(),
            "sections": [(1, body), (2, "Conclusion.")],
            "image_results": [],
            "user_id": 1,
            "job_id": "job-seo",
            "edited_md": "",
            "quality": {"duplication": 0.0},
        }
    )

    assert result["seo"]["slug"] == "quality-post"
    assert result["seo"]["schema_markup"]["@type"] == "Article"
    assert result["quality"]["duplication"] == 0.0
    prompt = llm.calls[0][1].content
    assert "tail" in prompt
    assert "Full article" in prompt


def test_finalize_blog_result_persists_quality_and_seo() -> None:
    from app.database import get_session
    from app.schemas.db_models import Blog
    from tests.helpers import create_user

    user = create_user()
    with next(get_session()) as session:
        session.add(
            Blog(
                job_id="job-quality",
                user_id=user.id,
                topic="Quality",
                status="processing",
            )
        )
        session.commit()

    with next(get_session()) as session:
        output = generation_service.GenerationOutput(
            plan=_plan(),
            seo={
                "meta_description": "meta",
                "keywords": "quality",
                "slug": "quality",
                "schema_markup": {"@type": "Article"},
            },
            quality={"citation": {"coverage": 1.0}},
            final="# Quality\n\nBody.",
        )
        blog = generation_service.finalize_blog_result(
            session,
            "job-quality",
            output,
        )
        assert blog is not None
        assert blog.slug == "quality"
        assert blog.seo_json is not None
        assert blog.quality_json is not None


@pytest.mark.asyncio
async def test_publishing_gate_blocks_unsupported_open_book_claims() -> None:
    import json

    from app.application.errors import ApplicationError
    from app.application.use_cases.publish_post import PublishPost
    from app.database import get_session
    from app.ports.publishers import PublisherRegistry
    from app.schemas.db_models import Blog
    from app.services.credential_service import ResolvedCredential
    from tests.fakes import FakePublisher

    blog = Blog(
        job_id="job-gate",
        user_id=1,
        topic="Quality",
        title="Quality",
        status="completed",
        quality_json=json.dumps(
            {
                "mode": "open_book",
                "citation": {
                    "coverage": 0.5,
                    "unsupported": ["An unsupported claim."],
                },
            }
        ),
    )
    with next(get_session()) as session:
        use_case = PublishPost(
            session,
            PublisherRegistry({"devto": FakePublisher()}),
            credential=ResolvedCredential(
                id=1,
                provider="devto",
                secret="secret",
            ),
        )

        with pytest.raises(ApplicationError):
            await use_case.execute("devto", blog, "body")


@pytest.mark.asyncio
async def test_image_plan_respects_the_job_image_budget(monkeypatch) -> None:
    from app.nodes.reducer.decide_images import DecideImages
    from app.schemas.models import ImageDecision, ImageDecisionList
    from app.settings import get_settings
    from tests.fakes import FakeLLM, SequentialIds

    settings = get_settings()
    monkeypatch.setattr(settings, "job_image_budget", 3)
    decisions = [
        ImageDecision(
            task_id=1,
            placeholder=f"[[IMAGE_{index}]]",
            filename=f"image-{index}.png",
            alt="diagram",
            caption="caption",
            prompt="draw",
        )
        for index in range(1, 6)
    ]
    llm = FakeLLM(
        structured={ImageDecisionList: ImageDecisionList(decisions=decisions)}
    )
    result = await DecideImages(
        llm,
        SequentialIds("img"),
        settings=settings,
    )({"plan": _plan(), "edited_md": "body"})

    assert len(result["image_specs"]) == 3
