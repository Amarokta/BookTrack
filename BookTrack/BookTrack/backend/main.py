"""BookTrack — веб-приложение для учёта прочитанных книг (FastAPI + SQLite)."""

import sqlite3
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

from backend.database import BASE_DIR, get_db, get_session_days, init_db
from backend.recommendations import recommend, recommend_by_genre
from backend.schemas import BookCreate, BookUpdate, LoginIn, RegisterIn
from backend.security import hash_password, new_token, verify_password
from backend.seed_data import GENRES

FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="BookTrack API",
    version="1.0.0",
    description="API личной библиотеки: учёт прочитанных книг, оценки, отзывы, рекомендации.",
    lifespan=lifespan,
)

bearer = HTTPBearer(auto_error=False, description="Токен, полученный при входе")
DB = Annotated[sqlite3.Connection, Depends(get_db)]


# ---------- служебное ----------


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    """Возвращает одно понятное сообщение об ошибке вместо технического списка."""
    message = "Проверьте правильность введённых данных"
    for err in exc.errors():
        if err.get("type") == "missing":
            message = "Заполните все обязательные поля"
        elif err.get("type") == "value_error":
            message = str(err.get("msg", message)).removeprefix("Value error, ")
        break
    return JSONResponse(status_code=422, content={"detail": message})


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: DB,
) -> sqlite3.Row:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Требуется вход в систему")
    row = db.execute(
        "SELECT u.id, u.name, u.email FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token = ? AND s.expires_at > ?",
        (credentials.credentials, _iso(_now())),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Сессия истекла. Войдите снова")
    return row


CurrentUser = Annotated[sqlite3.Row, Depends(get_current_user)]


def _create_session(db: sqlite3.Connection, user_id: int) -> str:
    token = new_token()
    expires = _now() + timedelta(days=get_session_days())
    db.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, _iso(expires)),
    )
    return token


@app.get("/health", tags=["Служебное"], summary="Проверка работоспособности")
def health():
    return {"status": "ok"}


# ---------- аутентификация ----------


@app.post("/api/auth/register", status_code=201, tags=["Аутентификация"])
def register(data: RegisterIn, db: DB):
    if db.execute("SELECT 1 FROM users WHERE email = ?", (data.email,)).fetchone():
        raise HTTPException(
            status_code=409, detail="Пользователь с таким email уже зарегистрирован"
        )
    try:
        cur = db.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (data.name, data.email, hash_password(data.password), _iso(_now())),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409, detail="Пользователь с таким email уже зарегистрирован"
        ) from None
    token = _create_session(db, cur.lastrowid)
    db.commit()
    return {
        "message": "Регистрация прошла успешно",
        "token": token,
        "user": {"id": cur.lastrowid, "name": data.name, "email": data.email},
    }


@app.post("/api/auth/login", tags=["Аутентификация"])
def login(data: LoginIn, db: DB):
    row = db.execute(
        "SELECT id, name, email, password_hash FROM users WHERE email = ?",
        (data.email.strip().lower(),),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Пользователь с таким email не найден")
    if not verify_password(data.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Неверный пароль")
    token = _create_session(db, row["id"])
    db.commit()
    return {
        "token": token,
        "user": {"id": row["id"], "name": row["name"], "email": row["email"]},
    }


@app.post("/api/auth/logout", tags=["Аутентификация"])
def logout(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)], db: DB):
    if credentials is not None:
        db.execute("DELETE FROM sessions WHERE token = ?", (credentials.credentials,))
        db.commit()
    return {"message": "Вы вышли из системы"}


@app.get("/api/auth/me", tags=["Аутентификация"])
def me(user: CurrentUser):
    return {"id": user["id"], "name": user["name"], "email": user["email"]}


# ---------- книги пользователя ----------


@app.get("/api/genres", tags=["Книги"], summary="Список жанров")
def genres():
    return GENRES


def _user_books(db: sqlite3.Connection, user_id: int) -> list[dict]:
    rows = db.execute("SELECT * FROM books WHERE user_id = ? ORDER BY id DESC", (user_id,))
    return [dict(r) for r in rows]


def _get_book(db: sqlite3.Connection, user_id: int, book_id: int) -> dict:
    row = db.execute(
        "SELECT * FROM books WHERE id = ? AND user_id = ?", (book_id, user_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Книга не найдена")
    return dict(row)


@app.get("/api/books", tags=["Книги"], summary="Список прочитанных книг (поиск и фильтр)")
def list_books(user: CurrentUser, db: DB, q: str = "", genre: str = ""):
    books = _user_books(db, user["id"])
    query = q.strip().casefold()
    if query:  # поиск в Python, т.к. LIKE в SQLite не учитывает регистр кириллицы
        books = [
            b for b in books if query in b["title"].casefold() or query in b["author"].casefold()
        ]
    if genre:
        books = [b for b in books if b["genre"] == genre]
    return books


@app.post("/api/books", status_code=201, tags=["Книги"], summary="Добавить книгу")
def add_book(data: BookCreate, user: CurrentUser, db: DB):
    existing = {b["title"].casefold() for b in _user_books(db, user["id"])}
    if data.title.casefold() in existing:
        raise HTTPException(status_code=409, detail="Эта книга уже есть в вашем списке")
    now = _iso(_now())
    cur = db.execute(
        "INSERT INTO books (user_id, title, author, genre, description, rating, review, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (user["id"], data.title, data.author, data.genre, data.description,
         data.rating, data.review, now, now),
    )
    db.commit()
    return _get_book(db, user["id"], cur.lastrowid)


@app.get("/api/books/{book_id}", tags=["Книги"], summary="Страница книги")
def get_book(book_id: int, user: CurrentUser, db: DB):
    return _get_book(db, user["id"], book_id)


@app.patch("/api/books/{book_id}", tags=["Книги"], summary="Изменить оценку, отзыв и другие поля")
def update_book(book_id: int, data: BookUpdate, user: CurrentUser, db: DB):
    _get_book(db, user["id"], book_id)
    changes = data.model_dump(exclude_unset=True)
    if changes:
        # имена столбцов берутся только из полей схемы BookUpdate, а не из запроса
        assignments = ", ".join(f"{name} = ?" for name in changes)
        db.execute(
            f"UPDATE books SET {assignments}, updated_at = ? WHERE id = ? AND user_id = ?",
            (*changes.values(), _iso(_now()), book_id, user["id"]),
        )
        db.commit()
    return _get_book(db, user["id"], book_id)


@app.delete("/api/books/{book_id}", status_code=204, tags=["Книги"], summary="Удалить книгу")
def delete_book(book_id: int, user: CurrentUser, db: DB):
    _get_book(db, user["id"], book_id)
    db.execute("DELETE FROM books WHERE id = ? AND user_id = ?", (book_id, user["id"]))
    db.commit()


# ---------- рекомендации и статистика ----------


@app.get("/api/recommendations", tags=["Рекомендации"], summary="Рекомендации по жанрам")
def recommendations(user: CurrentUser, db: DB, genre: str = ""):
    books = _user_books(db, user["id"])
    catalog = [dict(r) for r in db.execute("SELECT * FROM catalog ORDER BY id")]
    if genre:
        if genre not in GENRES:
            raise HTTPException(status_code=422, detail="Выберите жанр из списка")
        return recommend_by_genre(genre, books, catalog)
    return recommend(books, catalog)


@app.get("/api/stats", tags=["Статистика"], summary="Статистика чтения")
def stats(user: CurrentUser, db: DB):
    books = _user_books(db, user["id"])
    ratings = [b["rating"] for b in books if b["rating"]]
    by_genre = Counter(b["genre"] for b in books)
    return {
        "total": len(books),
        "rated": len(ratings),
        "average_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "reviews": sum(1 for b in books if b["review"].strip()),
        "by_genre": [{"genre": g, "count": c} for g, c in by_genre.most_common()],
    }


# Статические файлы интерфейса подключаются последними, чтобы не перекрывать маршруты API.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
