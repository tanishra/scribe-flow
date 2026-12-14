import pytest

from app.nodes.reducer import ImageWorkerNode
from app.services import storage_service


class FakeImageGenerator:
    async def generate(self, prompt: str) -> bytes:
        return b"png-bytes"


def _spec(filename: str = "image.png") -> dict:
    return {
        "placeholder": "[[IMAGE_1]]",
        "filename": filename,
        "alt": "diagram",
        "caption": "A diagram",
        "prompt": "draw a diagram",
        "size": "1024x1024",
        "quality": "medium",
    }


@pytest.mark.asyncio
async def test_image_worker_writes_under_job_scope(monkeypatch, tmp_path):
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")

    result = await ImageWorkerNode(FakeImageGenerator())(
        {"spec": _spec(), "user_id": 7, "job_id": "job-x", "task_id": 1}
    )

    path = tmp_path / "images" / "7" / "job-x" / "image.png"
    assert path.read_bytes() == b"png-bytes"
    replacement = result["image_results"][0][1]
    assert "/api/v1/assets/job-x/image.png" in replacement


@pytest.mark.asyncio
async def test_image_worker_rejects_traversal_filename(monkeypatch, tmp_path):
    monkeypatch.setattr(storage_service, "IMAGE_ROOT", tmp_path / "images")

    with pytest.raises(ValueError):
        await ImageWorkerNode(FakeImageGenerator())(
            {
                "spec": _spec("../../app/main.py"),
                "user_id": 7,
                "job_id": "job-x",
                "task_id": 1,
            }
        )
