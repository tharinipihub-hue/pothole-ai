import sqlite3
from pathlib import Path
from .config import ROOT, settings
def db_path() -> Path:
    path=Path(settings.database_url.removeprefix("sqlite:///")); return path if path.is_absolute() else ROOT / path
def connection() -> sqlite3.Connection:
    path=db_path(); path.parent.mkdir(parents=True,exist_ok=True); con=sqlite3.connect(path); con.row_factory=sqlite3.Row; con.execute("PRAGMA foreign_keys=ON"); return con
def initialize() -> None:
    with connection() as con: con.executescript("""
    CREATE TABLE IF NOT EXISTS detections (id INTEGER PRIMARY KEY,image_path TEXT NOT NULL,pothole_detected INTEGER NOT NULL,confidence INTEGER NOT NULL,severity TEXT,description TEXT NOT NULL,evidence TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS locations (id INTEGER PRIMARY KEY,detection_id INTEGER NOT NULL UNIQUE,latitude REAL NOT NULL,longitude REAL NOT NULL,address TEXT,captured_at TEXT NOT NULL,FOREIGN KEY(detection_id) REFERENCES detections(id));
    CREATE TABLE IF NOT EXISTS complaints (id INTEGER PRIMARY KEY,detection_id INTEGER NOT NULL UNIQUE,complaint_number TEXT UNIQUE,title TEXT NOT NULL,description TEXT NOT NULL,latitude REAL NOT NULL,longitude REAL NOT NULL,address TEXT,status TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,submitted_at TEXT,FOREIGN KEY(detection_id) REFERENCES detections(id));
    """)
