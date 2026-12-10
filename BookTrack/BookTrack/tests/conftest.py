import pytest
from fastapi.testclient import TestClient

from backend.main import app

USER = {"name": "Анна", "email": "anna@example.com", "password": "secret123"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Клиент API с чистой временной базой данных для каждого теста."""
    monkeypatch.setenv("BOOKTRACK_DB", str(tmp_path / "test.db"))
    with TestClient(app) as test_client:
        yield test_client


def register(client, **overrides):
    payload = {**USER, **overrides}
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture
def auth(client):
    """Заголовки авторизации для зарегистрированного пользователя."""
    return register(client)


def make_book(title="Дюна", author="Фрэнк Герберт", genre="Фантастика", **extra):
    return {"title": title, "author": author, "genre": genre, **extra}
