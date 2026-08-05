"""
heavy_store.py — persistent storage for the HEAVY section's style reference
images.

Render's free-tier filesystem is ephemeral, so folder-only references vanish on
every deploy. The heavy pool therefore lives in the same database as the
library (Postgres in prod, SQLite locally) and is restored to a working folder
at boot, where gemini_client and the static file routes can use it as plain
files.

Deliberately a separate module and a separate table: the classic reference
folder and store.py are untouched.
"""

from __future__ import annotations
import os, sqlite3
import store


def init():
    c = store._conn()
    cur = c.cursor()
    if store._is_pg():
        cur.execute("""
        CREATE TABLE IF NOT EXISTS heavy_references(
            name TEXT PRIMARY KEY,
            img BYTEA,
            created_at TIMESTAMP DEFAULT NOW()
        )""")
    else:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS heavy_references(
            name TEXT PRIMARY KEY,
            img BLOB,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
    c.commit()
    cur.close()
    c.close()


def save_ref(name, data):
    c = store._conn(); cur = c.cursor(); p = store._ph()
    blob = store._pg.Binary(data) if store._is_pg() else sqlite3.Binary(data)
    if store._is_pg():
        cur.execute(
            f"INSERT INTO heavy_references(name,img) VALUES({p},{p}) "
            f"ON CONFLICT(name) DO UPDATE SET img=EXCLUDED.img",
            (name, blob))
    else:
        cur.execute(
            f"INSERT OR REPLACE INTO heavy_references(name,img) VALUES({p},{p})",
            (name, blob))
    c.commit(); cur.close(); c.close()


def delete_ref(name):
    c = store._conn(); cur = c.cursor(); p = store._ph()
    cur.execute(f"DELETE FROM heavy_references WHERE name={p}", (name,))
    c.commit(); cur.close(); c.close()


def list_names():
    c = store._conn(); cur = c.cursor()
    cur.execute("SELECT name FROM heavy_references ORDER BY name ASC")
    rows = cur.fetchall()
    cur.close(); c.close()
    return [r[0] for r in rows]


def get_ref(name):
    c = store._conn(); cur = c.cursor(); p = store._ph()
    cur.execute(f"SELECT img FROM heavy_references WHERE name={p}", (name,))
    row = cur.fetchone()
    cur.close(); c.close()
    if not row:
        return None
    return bytes(row[0])


def restore_to_dir(dirpath):
    """Write every stored ref into dirpath (called at boot; idempotent)."""
    os.makedirs(dirpath, exist_ok=True)
    for name in list_names():
        target = os.path.join(dirpath, os.path.basename(name))
        if os.path.exists(target):
            continue
        data = get_ref(name)
        if data:
            with open(target, "wb") as f:
                f.write(data)
