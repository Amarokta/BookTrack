"""Автоматические тесты API BookTrack (12 тестов): запуск командой `pytest`."""

import sqlite3

from backend.database import get_db_path
from tests.conftest import USER, make_book, register


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_register_success_and_password_is_hashed(client):
    """TC-01: успешная регистрация; пароль хранится только в виде хеша."""
    response = client.post("/api/auth/register", json=USER)
    assert response.status_code == 201
    assert response.json()["message"] == "Регистрация прошла успешно"

    conn = sqlite3.connect(get_db_path())
    stored = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    conn.close()
    assert stored != USER["password"]
    assert stored.startswith("pbkdf2_sha256$")

    login = client.post("/api/auth/login", json={"email": USER["email"], "password": "secret123"})
    assert login.status_code == 200
    assert "token" in login.json()


def test_register_invalid_email(client):
    """TC-02: некорректный email — понятная ошибка, учётная запись не создаётся."""
    response = client.post("/api/auth/register", json={**USER, "email": "not-an-email"})
    assert response.status_code == 422
    assert "email" in response.json()["detail"].lower()
    login = client.post("/api/auth/login", json={"email": "not-an-email", "password": "secret123"})
    assert login.status_code == 401


def test_register_duplicate_email(client):
    register(client)
    response = client.post("/api/auth/register", json={**USER, "name": "Другая"})
    assert response.status_code == 409


def test_login_wrong_password(client):
    """TC-03: вход с неверным паролем."""
    register(client)
    response = client.post("/api/auth/login", json={"email": USER["email"], "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Неверный пароль"


def test_access_control(client, auth):
    """Без токена доступа нет; чужие книги недоступны."""
    assert client.get("/api/books").status_code == 401
    assert client.get("/api/books", headers={"Authorization": "Bearer fake"}).status_code == 401

    book_id = client.post("/api/books", json=make_book(), headers=auth).json()["id"]
    other = register(client, name="Иван", email="ivan@example.com")
    assert client.get(f"/api/books/{book_id}", headers=other).status_code == 404
    assert client.get("/api/books", headers=other).json() == []


def test_add_book_list_and_delete(client, auth):
    """TC-04: книга сохраняется и отображается в личном списке; удаление."""
    response = client.post("/api/books", json=make_book(), headers=auth)
    assert response.status_code == 201
    book = response.json()
    assert book["title"] == "Дюна"
    assert book["rating"] is None

    listing = client.get("/api/books", headers=auth).json()
    assert [b["id"] for b in listing] == [book["id"]]
    assert client.get(f"/api/books/{book['id']}", headers=auth).json()["author"] == "Фрэнк Герберт"
    assert client.post("/api/books", json=make_book(), headers=auth).status_code == 409

    assert client.delete(f"/api/books/{book['id']}", headers=auth).status_code == 204
    assert client.get("/api/books", headers=auth).json() == []


def test_title_validation(client, auth):
    """TC-05 и TC-10: пустое название отклоняется; граница длины — 500 символов."""
    empty = client.post("/api/books", json=make_book(title="   "), headers=auth)
    assert empty.status_code == 422
    assert empty.json()["detail"] == "Название книги не может быть пустым"

    boundary = client.post("/api/books", json=make_book(title="А" * 500), headers=auth)
    assert boundary.status_code == 201
    too_long = client.post("/api/books", json=make_book(title="Б" * 501), headers=auth)
    assert too_long.status_code == 422
    assert "слишком длинное" in too_long.json()["detail"]


def test_rating_and_review(client, auth):
    """TC-06, TC-07 и регрессия BUG-02: оценку можно изменить повторно."""
    book_id = client.post("/api/books", json=make_book(), headers=auth).json()["id"]

    first = client.patch(
        f"/api/books/{book_id}", json={"rating": 4, "review": "Сильная книга"}, headers=auth
    )
    assert first.status_code == 200
    assert (first.json()["rating"], first.json()["review"]) == (4, "Сильная книга")

    second = client.patch(f"/api/books/{book_id}", json={"rating": 2}, headers=auth)
    assert second.json()["rating"] == 2
    assert second.json()["review"] == "Сильная книга"

    invalid = client.patch(f"/api/books/{book_id}", json={"rating": 6}, headers=auth)
    assert invalid.status_code == 422
    stats = client.get("/api/stats", headers=auth).json()
    assert (stats["total"], stats["average_rating"], stats["reviews"]) == (1, 2.0, 1)


def test_empty_library(client, auth):
    """TC-08: пустой список — не ошибка."""
    assert client.get("/api/books", headers=auth).json() == []
    stats = client.get("/api/stats", headers=auth).json()
    assert stats["total"] == 0
    assert stats["average_rating"] is None


def test_search_and_filter(client, auth):
    """TC-09: поиск по части названия или автора без учёта регистра; фильтр по жанру."""
    for book in (
        make_book("Тень ветра", "Карлос Руис Сафон", "Современная проза"),
        make_book("Дюна", "Фрэнк Герберт", "Фантастика"),
        make_book("Солярис", "Станислав Лем", "Фантастика"),
    ):
        assert client.post("/api/books", json=book, headers=auth).status_code == 201

    by_title = client.get("/api/books", params={"q": "ВЕТРА"}, headers=auth).json()
    assert [b["title"] for b in by_title] == ["Тень ветра"]
    by_author = client.get("/api/books", params={"q": "лем"}, headers=auth).json()
    assert [b["title"] for b in by_author] == ["Солярис"]
    by_genre = client.get("/api/books", params={"genre": "Фантастика"}, headers=auth).json()
    assert {b["title"] for b in by_genre} == {"Дюна", "Солярис"}


def test_recommendations_by_genre(client, auth):
    """Рекомендации: подборка для новичка, персональные и по выбранному жанру."""
    starter = client.get("/api/recommendations", headers=auth).json()
    assert starter["mode"] == "starter"
    assert len({item["genre"] for item in starter["items"]}) > 3

    client.post("/api/books", json=make_book(rating=5), headers=auth)
    personal = client.get("/api/recommendations", headers=auth).json()
    assert personal["mode"] == "personal"
    assert personal["favorite_genres"][0] == "Фантастика"
    assert personal["items"]
    assert all(item["genre"] == "Фантастика" for item in personal["items"])
    assert "Дюна" not in [item["title"] for item in personal["items"]]

    detective = client.get("/api/recommendations", params={"genre": "Детектив"}, headers=auth)
    assert all(item["genre"] == "Детектив" for item in detective.json()["items"])
    bad = client.get("/api/recommendations", params={"genre": "Выдуманный"}, headers=auth)
    assert bad.status_code == 422
