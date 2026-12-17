import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone

_file = Path(os.getenv("DB_FILE", "data/board.sqlite"))
_file.parent.mkdir(parents=True, exist_ok=True)


def _connect():
    db = sqlite3.connect(_file, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def connect():
    db = _connect()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def transaction():
    db = _connect()
    try:
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _table_exists(db, table_name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone() is not None


def _columns(db, table_name):
    return {
        row["name"]
        for row in db.execute(f"PRAGMA table_info({table_name})")
    }


with connect() as db:
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            author_id INTEGER NOT NULL,
            capacity INTEGER NOT NULL DEFAULT 1 CHECK (capacity > 0),
            status TEXT NOT NULL DEFAULT 'OPEN'
                CHECK (status IN ('OPEN', 'CLOSED')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            closed_at TEXT
        )
        """
    )

    post_columns = _columns(db, "posts")
    if "capacity" not in post_columns:
        db.execute(
            """
            ALTER TABLE posts
            ADD COLUMN capacity INTEGER NOT NULL DEFAULT 1 CHECK (capacity > 0)
            """
        )
    if "status" not in post_columns:
        db.execute(
            """
            ALTER TABLE posts
            ADD COLUMN status TEXT NOT NULL DEFAULT 'OPEN'
                CHECK (status IN ('OPEN', 'CLOSED'))
            """
        )
    if "closed_at" not in post_columns:
        db.execute("ALTER TABLE posts ADD COLUMN closed_at TEXT")

    if _table_exists(db, "applications"):
        foreign_tables = {
            row["table"]
            for row in db.execute("PRAGMA foreign_key_list(applications)")
        }
        if "recruitments" in foreign_tables:
            old_count = db.execute(
                "SELECT COUNT(*) FROM applications"
            ).fetchone()[0]
            if old_count:
                raise RuntimeError(
                    "기존 applications 데이터가 있어 자동 변경할 수 없습니다. "
                    "DB를 백업하고 확인해 주세요."
                )
            db.execute("DROP TABLE applications")

    if _table_exists(db, "recruitments"):
        old_count = db.execute(
            "SELECT COUNT(*) FROM recruitments"
        ).fetchone()[0]
        if old_count:
            raise RuntimeError(
                "기존 recruitments 데이터가 있어 자동 변경할 수 없습니다. "
                "DB를 백업하고 확인해 주세요."
            )
        db.execute("DROP TABLE recruitments")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            applicant_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            status TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING', 'ACCEPTED', 'REJECTED', 'CANCELLED')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (post_id, applicant_id)
        )
        """
    )
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_applications_post_status "
        "ON applications(post_id, status)"
    )


def _public_user(row):
    if row is None:
        return None
    return dict(id=row["id"], name=row["name"], email=row["email"])


def get_user_by_id(user_id):
    with connect() as db:
        row = db.execute(
            "SELECT id, name, email FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
    return _public_user(row)


def get_user_by_email(email):
    with connect() as db:
        row = db.execute(
            """
            SELECT id, name, email, password_hash, salt
            FROM users
            WHERE email=? COLLATE NOCASE
            """,
            (email,),
        ).fetchone()

    if row is None:
        return None

    return dict(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        passwordHash=row["password_hash"],
        salt=row["salt"],
    )


def create_user(name, email, password_hash, salt):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        user_id = db.execute(
            """
            INSERT INTO users(name, email, password_hash, salt, created_at)
            VALUES(?,?,?,?,?)
            """,
            (name, email, password_hash, salt, now),
        ).lastrowid
    return get_user_by_id(user_id)


def _post_shape(row):
    if row is None:
        return None
    return dict(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        authorId=row["author_id"],
        authorName=row["author_name"],
        capacity=row["capacity"],
        acceptedCount=row["accepted_count"],
        status=row["status"],
        createdAt=row["created_at"],
        updatedAt=row["updated_at"],
        closedAt=row["closed_at"],
    )


def _post_select():
    return """
        SELECT p.*,
               u.name AS author_name,
               (SELECT COUNT(*) FROM applications a
                WHERE a.post_id=p.id AND a.status='ACCEPTED') AS accepted_count
        FROM posts p
        LEFT JOIN users u ON u.id=p.author_id
    """


def list_posts():
    with connect() as db:
        rows = db.execute(
            _post_select() + " ORDER BY p.id DESC"
        ).fetchall()
    return [_post_shape(row) for row in rows]


def get_post(post_id, db=None):
    query = _post_select() + " WHERE p.id=?"
    if db is not None:
        return _post_shape(db.execute(query, (post_id,)).fetchone())

    with connect() as conn:
        row = conn.execute(query, (post_id,)).fetchone()
    return _post_shape(row)


def create_post(data, user_id):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        post_id = db.execute(
            """
            INSERT INTO posts(
                title, content, author_id, capacity, status, created_at, updated_at
            )
            VALUES(?,?,?,?,?,?,?)
            """,
            (
                data["title"],
                data["content"],
                user_id,
                data.get("capacity", 1),
                "OPEN",
                now,
                now,
            ),
        ).lastrowid
    return get_post(post_id)


def update_post(post_id, data):
    with connect() as db:
        db.execute(
            """
            UPDATE posts
            SET title=?, content=?, updated_at=?
            WHERE id=?
            """,
            (
                data["title"],
                data["content"],
                datetime.now(timezone.utc).isoformat(),
                post_id,
            ),
        )
    return get_post(post_id)


def delete_post(post_id):
    with connect() as db:
        db.execute("DELETE FROM posts WHERE id=?", (post_id,))


def _application_shape(row):
    if row is None:
        return None
    return dict(
        id=row["id"],
        postId=row["post_id"],
        applicantId=row["applicant_id"],
        applicantName=row["applicant_name"],
        status=row["status"],
        createdAt=row["created_at"],
        updatedAt=row["updated_at"],
    )


def _application_select():
    return """
        SELECT a.*, u.name AS applicant_name
        FROM applications a
        JOIN users u ON u.id=a.applicant_id
    """


def get_application(application_id, db=None):
    query = _application_select() + " WHERE a.id=?"
    if db is not None:
        return _application_shape(
            db.execute(query, (application_id,)).fetchone()
        )

    with connect() as conn:
        row = conn.execute(query, (application_id,)).fetchone()
    return _application_shape(row)


def list_post_applications(post_id):
    with connect() as db:
        rows = db.execute(
            _application_select()
            + " WHERE a.post_id=? ORDER BY a.created_at, a.id",
            (post_id,),
        ).fetchall()
    return [_application_shape(row) for row in rows]


def list_my_applications(applicant_id):
    with connect() as db:
        rows = db.execute(
            _application_select()
            + " WHERE a.applicant_id=? ORDER BY a.created_at DESC, a.id DESC",
            (applicant_id,),
        ).fetchall()
    return [_application_shape(row) for row in rows]


def create_application(post_id, applicant_id, db):
    now = datetime.now(timezone.utc).isoformat()
    application_id = db.execute(
        """
        INSERT INTO applications(post_id, applicant_id, status, created_at, updated_at)
        VALUES(?, ?, 'PENDING', ?, ?)
        """,
        (post_id, applicant_id, now, now),
    ).lastrowid
    return get_application(application_id, db)


def set_application_status(application_id, status, db):
    db.execute(
        "UPDATE applications SET status=?, updated_at=? WHERE id=?",
        (status, datetime.now(timezone.utc).isoformat(), application_id),
    )
    return get_application(application_id, db)


def count_accepted(post_id, db):
    return db.execute(
        """
        SELECT COUNT(*)
        FROM applications
        WHERE post_id=? AND status='ACCEPTED'
        """,
        (post_id,),
    ).fetchone()[0]


def close_post(post_id, db):
    now = datetime.now(timezone.utc).isoformat()
    db.execute(
        """
        UPDATE posts
        SET status='CLOSED', updated_at=?, closed_at=?
        WHERE id=?
        """,
        (now, now, post_id),
    )


def reject_pending(post_id, db):
    now = datetime.now(timezone.utc).isoformat()
    db.execute(
        """
        UPDATE applications
        SET status='REJECTED', updated_at=?
        WHERE post_id=? AND status='PENDING'
        """,
        (now, post_id),
    )
