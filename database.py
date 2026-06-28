import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "findride.db"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

MIGRATIONS = [
    "ALTER TABLE rides ADD COLUMN pickup_lat REAL",
    "ALTER TABLE rides ADD COLUMN pickup_lng REAL",
    "ALTER TABLE rides ADD COLUMN dest_lat REAL",
    "ALTER TABLE rides ADD COLUMN dest_lng REAL",
    "ALTER TABLE rides ADD COLUMN route_polyline TEXT",
    "ALTER TABLE rides ADD COLUMN distance_km REAL",
    "ALTER TABLE bookings ADD COLUMN pickup_location TEXT",
    "ALTER TABLE bookings ADD COLUMN destination TEXT",
    "ALTER TABLE bookings ADD COLUMN pickup_lat REAL",
    "ALTER TABLE bookings ADD COLUMN pickup_lng REAL",
    "ALTER TABLE bookings ADD COLUMN dest_lat REAL",
    "ALTER TABLE bookings ADD COLUMN dest_lng REAL",
]


def get_db_connection():
    """Create and return a SQLite connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def run_migrations(conn):
    """Apply schema updates to existing databases."""
    for statement in MIGRATIONS:
        try:
            conn.execute(statement)
        except sqlite3.OperationalError:
            pass

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ride_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            passenger_id INTEGER NOT NULL,
            pickup_location TEXT NOT NULL,
            destination TEXT NOT NULL,
            pickup_lat REAL,
            pickup_lng REAL,
            dest_lat REAL,
            dest_lng REAL,
            preferred_date TEXT,
            seats_needed INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'matched', 'cancelled')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (passenger_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    conn.commit()


def init_db():
    """Create database tables and insert default/sample data."""
    conn = get_db_connection()
    with open(SCHEMA_PATH, "r", encoding="utf-8") as file:
        conn.executescript(file.read())
    conn.commit()
    conn.close()


def setup_database():
    """Initialize or migrate the database."""
    if not Path(DB_PATH).exists():
        init_db()
        return
    conn = get_db_connection()
    run_migrations(conn)
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
