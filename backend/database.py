"""SQLite connections and schema, independent of the rendering frontend."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


@contextmanager
def connect_database(path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect_database(path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                tileset_url TEXT,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS point_cloud_analyses (
                id TEXT PRIMARY KEY,
                analyzed_at TEXT NOT NULL,
                result_json TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                source_name TEXT NOT NULL,
                source_extension TEXT NOT NULL,
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                percent INTEGER NOT NULL DEFAULT 0,
                size_bytes INTEGER NOT NULL,
                coordinate_unit TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tileset_path TEXT,
                analysis_json TEXT,
                error TEXT,
                deleted_at TEXT
            )
            """
        )
        connection.execute('''CREATE TABLE IF NOT EXISTS registrations (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, percent INTEGER NOT NULL DEFAULT 0,
            parameters_json TEXT NOT NULL, result_json TEXT, error TEXT, created_at TEXT NOT NULL
        )''')
        connection.execute('''CREATE TABLE IF NOT EXISTS goaf_volumes (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, percent INTEGER NOT NULL DEFAULT 0,
            parameters_json TEXT NOT NULL, result_json TEXT, error TEXT, created_at TEXT NOT NULL
        )''')
        connection.execute('''CREATE TABLE IF NOT EXISTS reconstructions (
            id TEXT PRIMARY KEY, status TEXT NOT NULL, percent INTEGER NOT NULL DEFAULT 0,
            parameters_json TEXT NOT NULL, result_json TEXT, error TEXT, created_at TEXT NOT NULL
        )''')
        if 'georeference_json' not in {row['name'] for row in connection.execute('PRAGMA table_info(assets)')}:
            connection.execute('ALTER TABLE assets ADD COLUMN georeference_json TEXT')
        if 'mesh_info_json' not in {row['name'] for row in connection.execute('PRAGMA table_info(assets)')}:
            connection.execute('ALTER TABLE assets ADD COLUMN mesh_info_json TEXT')
        if 'source_crs' not in {row['name'] for row in connection.execute('PRAGMA table_info(assets)')}:
            connection.execute('ALTER TABLE assets ADD COLUMN source_crs TEXT')
        if 'source_crs_note' not in {row['name'] for row in connection.execute('PRAGMA table_info(assets)')}:
            connection.execute('ALTER TABLE assets ADD COLUMN source_crs_note TEXT')
