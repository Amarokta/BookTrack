"""Подбор рекомендаций по жанрам. Чистые функции без обращения к базе данных."""

# Вес жанра зависит от оценки книги: высокие оценки усиливают жанр, низкие — обнуляют.
RATING_WEIGHT = {5: 3.0, 4: 2.0, 3: 1.0, 2: 0.3, 1: 0.0}
UNRATED_WEIGHT = 1.0  # книга без оценки считается нейтральной


def _key(title: str) -> str:
    return title.strip().casefold()


def genre_scores(books: list[dict]) -> dict[str, float]:
    """Считает, насколько пользователю нравится каждый жанр (только положительные значения)."""
    scores: dict[str, float] = {}
    for book in books:
        weight = RATING_WEIGHT.get(book.get("rating"), UNRATED_WEIGHT)
        scores[book["genre"]] = scores.get(book["genre"], 0.0) + weight
    return {genre: score for genre, score in scores.items() if score > 0}


def _item(row: dict, reason: str) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "author": row["author"],
        "genre": row["genre"],
        "description": row["description"],
        "reason": reason,
    }


def _unread(catalog: list[dict], books: list[dict]) -> list[dict]:
    read = {_key(b["title"]) for b in books}
    return [row for row in catalog if _key(row["title"]) not in read]


def recommend_by_genre(genre: str, books: list[dict], catalog: list[dict]) -> dict:
    """Книги выбранного жанра, которых пользователь ещё не читал."""
    items = [
        _item(row, f"Жанр «{genre}», который вы выбрали")
        for row in _unread(catalog, books)
        if row["genre"] == genre
    ]
    return {"mode": "genre", "favorite_genres": [], "items": items}


def recommend(books: list[dict], catalog: list[dict], limit: int = 12) -> dict:
    """Персональные рекомендации по любимым жанрам; для новичка — подборка «для начала»."""
    unread = _unread(catalog, books)
    scores = genre_scores(books)

    if scores:
        favorites = sorted(scores, key=lambda g: (-scores[g], g))
        candidates = [row for row in unread if row["genre"] in scores]
        candidates.sort(key=lambda row: (-scores[row["genre"]], row["id"]))
        items = [_item(row, f"Вам нравится жанр «{row['genre']}»") for row in candidates[:limit]]
        return {"mode": "personal", "favorite_genres": favorites, "items": items}

    # Нет данных о вкусах — берём по одной книге из каждого жанра по кругу.
    by_genre: dict[str, list[dict]] = {}
    for row in unread:
        by_genre.setdefault(row["genre"], []).append(row)
    items = []
    for round_no in range(max((len(v) for v in by_genre.values()), default=0)):
        for rows in by_genre.values():
            if round_no < len(rows) and len(items) < limit:
                items.append(_item(rows[round_no], "Для начала: популярная книга своего жанра"))
    return {"mode": "starter", "favorite_genres": [], "items": items}
