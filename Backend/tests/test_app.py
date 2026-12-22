import os
import sys
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-at-least-32-chars")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as campus_app


@pytest.fixture
def client():
    campus_app.app.config.update(TESTING=True)
    return campus_app.app.test_client()


def test_app_rejects_short_secret():
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        campus_app.validate_secret_key("too-short")


def test_app_accepts_long_secret():
    secret = "a-random-secret-that-is-long-enough-for-tests"
    assert campus_app.validate_secret_key(secret) == secret


def test_post_without_csrf_token_is_rejected(client):
    response = client.post("/login", data={"email": "person@campus.edu", "password": "secret", "role": "STUDENT"})
    assert response.status_code == 400
    assert b"CSRF" in response.data


@pytest.mark.parametrize("path", ("/login", "/register"))
def test_auth_forms_include_csrf_token(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert b'name="csrf_token"' in response.data


def test_students_only_see_their_own_reports():
    assert campus_app.can_view_report("STUDENT", 4, 4)
    assert not campus_app.can_view_report("STUDENT", 4, 9)


def test_workers_only_see_reports_assigned_to_them():
    assert campus_app.can_view_report("WORKER", 7, 4, [7])
    assert not campus_app.can_view_report("WORKER", 8, 4, [7])


def test_admin_can_see_any_report():
    assert campus_app.can_view_report("ADMIN", 1, 99)


def test_report_status_changes_follow_the_workflow():
    assert campus_app.can_transition_status("SUBMITTED", "UNDER_REVIEW", "ADMIN")
    assert campus_app.can_transition_status("UNDER_REVIEW", "REJECTED", "ADMIN")
    assert campus_app.can_transition_status("ASSIGNED", "IN_PROGRESS", "WORKER", True)
    assert campus_app.can_transition_status("IN_PROGRESS", "RESOLVED", "WORKER", True)
    assert not campus_app.can_transition_status("SUBMITTED", "RESOLVED", "WORKER", True)
    assert not campus_app.can_transition_status("IN_PROGRESS", "RESOLVED", "WORKER", False)
    assert not campus_app.can_transition_status("RESOLVED", "IN_PROGRESS", "ADMIN", True)


def test_login_attempt_key_normalizes_email_case():
    secret = "test-secret"
    first = campus_app.login_attempt_key(secret, "127.0.0.1", "Person@Campus.edu")
    second = campus_app.login_attempt_key(secret, "127.0.0.1", "person@campus.edu")
    assert first == second


def test_upload_is_reencoded_with_a_server_generated_name(tmp_path):
    source = BytesIO()
    Image.new("RGB", (2, 2), (20, 80, 160)).save(source, format="PNG")
    upload = FileStorage(stream=BytesIO(source.getvalue()), filename="../../campus-photo.png")

    filename = campus_app.save_uploaded_image(upload, tmp_path)

    assert filename.endswith(".png")
    assert Path(filename).name == filename
    with Image.open(tmp_path / filename) as saved:
        assert saved.format == "PNG"


def test_upload_rejects_a_fake_image(tmp_path):
    upload = FileStorage(stream=BytesIO(b"not an image"), filename="photo.png")
    with pytest.raises(ValueError, match="valid image"):
        campus_app.save_uploaded_image(upload, tmp_path)


def test_upload_rejects_files_above_the_size_limit(tmp_path):
    contents = b"x" * (campus_app.MAX_IMAGE_SIZE + 1)
    upload = FileStorage(stream=BytesIO(contents), filename="photo.png")
    with pytest.raises(ValueError, match="10 MB"):
        campus_app.save_uploaded_image(upload, tmp_path)
