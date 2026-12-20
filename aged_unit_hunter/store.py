"""SQLite memory so you never pitch the same dealer twice in a week or the same VIN twice."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    dealer_key TEXT NOT NULL,
    vin TEXT NOT NULL,
    contacted_at TEXT NOT NULL,
    channel TEXT NOT NULL,
    asking REAL,
    offer REAL,
    days_on_market INTEGER,
    outcome TEXT DEFAULT 'pending',
    PRIMARY KEY (dealer_key, vin)
);
"""


class Store:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def vin_already_pitched(self, vin: str) -> bool:
        return self.db.execute("SELECT 1 FROM contacts WHERE vin=?", (vin,)).fetchone() is not None

    def dealer_in_cooldown(self, dealer_key: str, days: int) -> bool:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        row = self.db.execute(
            "SELECT 1 FROM contacts WHERE dealer_key=? AND contacted_at>=?", (dealer_key, cutoff)
        ).fetchone()
        return row is not None

    def record(self, dealer_key: str, vin: str, channel: str, asking: float, offer: float, dom: int):
        self.db.execute(
            "INSERT OR REPLACE INTO contacts (dealer_key, vin, contacted_at, channel, asking, offer, days_on_market)"
            " VALUES (?,?,?,?,?,?,?)",
            (dealer_key, vin, datetime.now(timezone.utc).isoformat(), channel, asking, offer, dom),
        )
        self.db.commit()
