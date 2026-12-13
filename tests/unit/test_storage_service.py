import pytest

from app.services import storage_service


def test_blog_paths_are_owner_and_job_scoped():
    first = storage_service.blog_path(1, "job-a")
    second = storage_service.blog_path(2, "job-a")
    assert first != second
    assert first.parent.name == "job-a"
    assert first.parent.parent.name == "1"


def test_image_paths_are_job_scoped():
    first = storage_service.image_path(1, "job-a", "one.png")
    second = storage_service.image_path(2, "job-a", "one.png")
    assert first != second


@pytest.mark.parametrize(
    "filename",
    ["../secret.png", "../../app/main.py", "/etc/passwd", "sub/dir.png", ""],
)
def test_image_path_rejects_traversal(filename):
    with pytest.raises(ValueError):
        storage_service.image_path(1, "job-a", filename)


def test_new_image_filename_is_unique_png():
    first = storage_service.new_image_filename()
    second = storage_service.new_image_filename()
    assert first != second
    assert first.endswith(".png")
    assert "/" not in first
