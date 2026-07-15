"""
store.py — persistent storage for the thumbnail library + concept registry.

Uses Postgres when DATABASE_URL is set (Render's managed Postgres), and falls
back to a local SQLite file for local testing. Same API either way.

Tables:
  thumbnails   every generated image: id, prompt, subject, mood, shot, caption,
               png bytes, created_at, parent_id (for refined versions)
  concepts     the "registry": word -> times seen, so the app learns which
               subjects/phrases you use most and can suggest them back.
"""

from __future__ import annotations
import os, io, time, json, sqlite3, re
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL", "")

_pg = None
if DATABASE_URL:
    try:
        import psycopg2
        import psycopg2.extras
        _pg = psycopg2
    except Exception:
        _pg = None


# --------------------------------------------------------------- connection
def _conn():
    if _pg and DATABASE_URL:
        url = DATABASE_URL
        # Render sometimes gives postg:// which psycopg2 accepts, keep as-is
        return _pg.connect(url, sslmode=os.environ.get("PGSSLMODE", "require"))
    # local fallback
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "thumbforge.db")
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    return c


def _is_pg():
    return bool(_pg and DATABASE_URL)


def _ph():
    """Placeholder token: %s for Postgres, ? for SQLite."""
    return "%s" if _is_pg() else "?"


# --------------------------------------------------------------- schema
def init():
    c = _conn()
    cur = c.cursor()
    if _is_pg():
        cur.execute("""
        CREATE TABLE IF NOT EXISTS thumbnails(
            id SERIAL PRIMARY KEY,
            prompt TEXT, subject TEXT, mood TEXT, shot TEXT, caption TEXT,
            png BYTEA, created_at TIMESTAMP DEFAULT NOW(),
            parent_id INTEGER
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS concepts(
            word TEXT PRIMARY KEY, count INTEGER DEFAULT 1,
            last_seen TIMESTAMP DEFAULT NOW()
        )""")
    else:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS thumbnails(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prompt TEXT, subject TEXT, mood TEXT, shot TEXT, caption TEXT,
            png BLOB, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            parent_id INTEGER
        )""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS concepts(
            word TEXT PRIMARY KEY, count INTEGER DEFAULT 1,
            last_seen TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
    c.commit()
    cur.close()
    c.close()


# --------------------------------------------------------------- thumbnails
def save_thumbnail(prompt, subject, mood, shot, caption, png_bytes, parent_id=None):
    c = _conn()
    cur = c.cursor()
    p = _ph()
    data = _pg.Binary(png_bytes) if _is_pg() else sqlite3.Binary(png_bytes)
    if _is_pg():
        cur.execute(
            f"INSERT INTO thumbnails(prompt,subject,mood,shot,caption,png,parent_id)"
            f" VALUES({p},{p},{p},{p},{p},{p},{p}) RETURNING id",
            (prompt, subject, mood, shot, caption, data, parent_id))
        new_id = cur.fetchone()[0]
    else:
        cur.execute(
            f"INSERT INTO thumbnails(prompt,subject,mood,shot,caption,png,parent_id)"
            f" VALUES({p},{p},{p},{p},{p},{p},{p})",
            (prompt, subject, mood, shot, caption, data, parent_id))
        new_id = cur.lastrowid
    c.commit(); cur.close(); c.close()
    return new_id


def get_png(thumb_id):
    c = _conn(); cur = c.cursor(); p = _ph()
    cur.execute(f"SELECT png FROM thumbnails WHERE id={p}", (thumb_id,))
    row = cur.fetchone()
    cur.close(); c.close()
    if not row:
        return None
    return bytes(row[0])


def list_thumbnails(limit=60):
    c = _conn(); cur = c.cursor()
    cur.execute("SELECT id,subject,mood,shot,caption,created_at,parent_id "
                "FROM thumbnails ORDER BY id DESC LIMIT " + str(int(limit)))
    rows = cur.fetchall()
    cur.close(); c.close()
    out = []
    for r in rows:
        out.append({"id": r[0], "subject": r[1], "mood": r[2], "shot": r[3],
                    "caption": r[4], "created_at": str(r[5]), "parent_id": r[6]})
    return out


def get_meta(thumb_id):
    c = _conn(); cur = c.cursor(); p = _ph()
    cur.execute(f"SELECT id,prompt,subject,mood,shot,caption,parent_id "
                f"FROM thumbnails WHERE id={p}", (thumb_id,))
    r = cur.fetchone()
    cur.close(); c.close()
    if not r:
        return None
    return {"id": r[0], "prompt": r[1], "subject": r[2], "mood": r[3],
            "shot": r[4], "caption": r[5], "parent_id": r[6]}


# --------------------------------------------------------------- concept registry
_STOP = set("a an the of in on at to and or with is are this that from for into "
            "his her its their your my our them he she it they you we".split())


def register_concepts(text):
    """Break a subject/prompt into meaningful words and bump their counts."""
    if not text:
        return
    words = re.findall(r"[a-zA-Z][a-zA-Z\-]{2,}", text.lower())
    words = [w for w in words if w not in _STOP]
    if not words:
        return
    c = _conn(); cur = c.cursor(); p = _ph()
    for w in set(words):
        if _is_pg():
            cur.execute(
                f"INSERT INTO concepts(word,count,last_seen) VALUES({p},1,NOW()) "
                f"ON CONFLICT(word) DO UPDATE SET count=concepts.count+1, last_seen=NOW()",
                (w,))
        else:
            cur.execute(
                f"INSERT INTO concepts(word,count,last_seen) VALUES({p},1,CURRENT_TIMESTAMP) "
                f"ON CONFLICT(word) DO UPDATE SET count=count+1, last_seen=CURRENT_TIMESTAMP",
                (w,))
    c.commit(); cur.close(); c.close()


def top_concepts(limit=25):
    c = _conn(); cur = c.cursor()
    cur.execute("SELECT word,count FROM concepts ORDER BY count DESC, word ASC "
                "LIMIT " + str(int(limit)))
    rows = cur.fetchall()
    cur.close(); c.close()
    return [{"word": r[0], "count": r[1]} for r in rows]
