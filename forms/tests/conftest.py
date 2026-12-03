import pytest

from app import auth, rate_limit, storage


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(storage, "SUBMISSIONS_FILE", tmp_path / "submissions.json")
    auth.clear_cache()
    rate_limit.reset()
    yield
