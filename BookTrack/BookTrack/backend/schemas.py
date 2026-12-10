"""Pydantic-схемы запросов с проверкой данных и понятными сообщениями об ошибках."""

import re

from pydantic import BaseModel, field_validator

from backend.seed_data import GENRES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MAX_TITLE = 500
MAX_AUTHOR = 200
MAX_DESCRIPTION = 2000
MAX_REVIEW = 5000


def _text(value, empty_message: str, max_len: int, too_long_message: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(empty_message)
    value = value.strip()
    if len(value) > max_len:
        raise ValueError(too_long_message)
    return value


def check_title(value) -> str:
    return _text(
        value,
        "Название книги не может быть пустым",
        MAX_TITLE,
        f"Название слишком длинное (максимум {MAX_TITLE} символов)",
    )


def check_author(value) -> str:
    return _text(
        value,
        "Укажите автора книги",
        MAX_AUTHOR,
        f"Имя автора слишком длинное (максимум {MAX_AUTHOR} символов)",
    )


def check_genre(value) -> str:
    if value not in GENRES:
        raise ValueError("Выберите жанр из списка")
    return value


def check_description(value) -> str:
    value = (value or "").strip()
    if len(value) > MAX_DESCRIPTION:
        raise ValueError(f"Описание слишком длинное (максимум {MAX_DESCRIPTION} символов)")
    return value


def check_review(value) -> str:
    value = (value or "").strip()
    if len(value) > MAX_REVIEW:
        raise ValueError(f"Отзыв слишком длинный (максимум {MAX_REVIEW} символов)")
    return value


def check_rating(value):
    if value is not None and not 1 <= value <= 5:
        raise ValueError("Оценка должна быть от 1 до 5")
    return value


class RegisterIn(BaseModel):
    name: str
    email: str
    password: str

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _text(v, "Введите имя", 50, "Имя слишком длинное (максимум 50 символов)")

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if len(v) > 254 or not EMAIL_RE.match(v):
            raise ValueError("Некорректный email. Пример: name@example.com")
        return v

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        if len(v) < 6:
            raise ValueError("Пароль должен содержать не менее 6 символов")
        if len(v) > 128:
            raise ValueError("Пароль слишком длинный (максимум 128 символов)")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


class _BookValidators(BaseModel):
    """Общие проверки полей книги (используются при создании и обновлении)."""

    @field_validator("title", check_fields=False)
    @classmethod
    def _title(cls, v):
        return check_title(v)

    @field_validator("author", check_fields=False)
    @classmethod
    def _author(cls, v):
        return check_author(v)

    @field_validator("genre", check_fields=False)
    @classmethod
    def _genre(cls, v):
        return check_genre(v)

    @field_validator("description", check_fields=False)
    @classmethod
    def _description(cls, v):
        return check_description(v)

    @field_validator("rating", check_fields=False)
    @classmethod
    def _rating(cls, v):
        return check_rating(v)

    @field_validator("review", check_fields=False)
    @classmethod
    def _review(cls, v):
        return check_review(v)


class BookCreate(_BookValidators):
    title: str
    author: str
    genre: str
    description: str = ""
    rating: int | None = None
    review: str = ""


class BookUpdate(_BookValidators):
    """Частичное обновление: меняются только переданные поля."""

    title: str | None = None
    author: str | None = None
    genre: str | None = None
    description: str | None = None
    rating: int | None = None
    review: str | None = None
