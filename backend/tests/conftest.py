import pytest


@pytest.fixture(autouse=True)
def database_url(monkeypatch):
    url = "postgresql://kata_test:local_test_only@127.0.0.1:55432/kata_test"
    monkeypatch.setenv("DATABASE_URL", url)
    return url
