import sqlite3
from typing import Optional

DB_PATH = "movies.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Ma'lumotlar bazasini ishga tushirish."""
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS movies (
                id    INTEGER PRIMARY KEY AUTOINCREMENT,
                code  TEXT    UNIQUE NOT NULL,
                title TEXT    NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS episodes (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                movie_id INTEGER NOT NULL,
                part_num INTEGER NOT NULL,
                file_id  TEXT    NOT NULL,
                FOREIGN KEY (movie_id) REFERENCES movies(id) ON DELETE CASCADE
            )
        """)
        conn.commit()


def add_movie(code: str, title: str) -> int:
    """Yangi kino qo'shish. Kino id sini qaytaradi."""
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO movies (code, title) VALUES (?, ?)", (code.upper(), title)
        )
        conn.commit()
        return cur.lastrowid


def add_episode(movie_id: int, part_num: int, file_id: str):
    """Kinoga yangi qism qo'shish."""
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO episodes (movie_id, part_num, file_id) VALUES (?, ?, ?)",
            (movie_id, part_num, file_id),
        )
        conn.commit()


def get_movie_by_code(code: str) -> Optional[dict]:
    """Kod bo'yicha kinoni topish."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM movies WHERE code = ?", (code.upper(),)
        ).fetchone()
        return dict(row) if row else None


def get_episodes(movie_id: int) -> list:
    """Kino barcha qismlarini tartib bilan olish."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM episodes WHERE movie_id = ? ORDER BY part_num",
            (movie_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_episode(movie_id: int, part_num: int) -> Optional[dict]:
    """Kino muayyan qismini olish."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM episodes WHERE movie_id = ? AND part_num = ?",
            (movie_id, part_num),
        ).fetchone()
        return dict(row) if row else None


def get_all_movies() -> list:
    """Barcha kinolar ro'yxatini olish."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT m.*, COUNT(e.id) as episode_count "
            "FROM movies m LEFT JOIN episodes e ON m.id = e.movie_id "
            "GROUP BY m.id ORDER BY m.id DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def delete_movie(movie_id: int):
    """Kinoni o'chirish."""
    with get_conn() as conn:
        conn.execute("DELETE FROM movies WHERE id = ?", (movie_id,))
        conn.commit()


def movie_code_exists(code: str) -> bool:
    """Kod allaqachon mavjudligini tekshirish."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM movies WHERE code = ?", (code.upper(),)
        ).fetchone()
        return row is not None
