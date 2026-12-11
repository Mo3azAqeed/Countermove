"""Daily snapshots. The ad libraries only show what is live today; saving a copy every day
gives us first-seen / last-seen dates, stop dates and full history. That history is the moat.

SQLite for the MVP; the schema maps one-to-one onto Postgres.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from .models import Ad, Brand, Creator

SCHEMA = """
CREATE TABLE IF NOT EXISTS brands (
  name TEXT PRIMARY KEY, domain TEXT, meta_page_id TEXT, meta_page_name TEXT,
  google_advertiser TEXT, tiktok_handle TEXT, is_own INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS ads (
  platform TEXT, ad_id TEXT, brand TEXT, first_seen TEXT, last_seen TEXT, active INTEGER,
  payload TEXT, PRIMARY KEY (platform, ad_id));
CREATE TABLE IF NOT EXISTS sightings (
  platform TEXT, ad_id TEXT, brand TEXT, seen_on TEXT, rank INTEGER, duplicates INTEGER,
  plays INTEGER, PRIMARY KEY (platform, ad_id, seen_on));
CREATE TABLE IF NOT EXISTS creators (
  platform TEXT, handle TEXT, brand TEXT, trust TEXT, first_seen TEXT, payload TEXT,
  PRIMARY KEY (platform, handle, brand));
CREATE TABLE IF NOT EXISTS calls (
  ts TEXT DEFAULT CURRENT_TIMESTAMP, customer TEXT, endpoint_id TEXT, params TEXT,
  status INTEGER, cost_usd REAL, call_id TEXT);
"""


class Store:
    def __init__(self, path: str | Path = "countermove.db"):
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def save_brand(self, b: Brand):
        self.db.execute("INSERT OR REPLACE INTO brands VALUES (?,?,?,?,?,?,?)",
                        (b.name, b.domain, b.meta_page_id, b.meta_page_name, b.google_advertiser,
                         b.tiktok_handle, int(b.is_own)))
        self.db.commit()

    def snapshot(self, brand: str, platform: str, ads: list[Ad], today: date) -> dict:
        """Record today's sightings. Returns what changed since the last snapshot."""
        t = today.isoformat()
        prev = {r[0] for r in self.db.execute(
            "SELECT ad_id FROM ads WHERE brand=? AND platform=? AND active=1", (brand, platform))}
        seen = set()
        for a in ads:
            seen.add(a.ad_id)
            row = self.db.execute("SELECT first_seen FROM ads WHERE platform=? AND ad_id=?",
                                  (a.platform, a.ad_id)).fetchone()
            first = row[0] if row else (a.started.isoformat() if a.started else t)
            self.db.execute("INSERT OR REPLACE INTO ads VALUES (?,?,?,?,?,?,?)",
                            (a.platform, a.ad_id, brand, first, t, int(a.is_active),
                             json.dumps(a.to_dict())))
            self.db.execute("INSERT OR REPLACE INTO sightings VALUES (?,?,?,?,?,?,?)",
                            (a.platform, a.ad_id, brand, t, a.rank, a.duplicates, a.plays))
        stopped = prev - seen
        if stopped:
            self.db.executemany("UPDATE ads SET active=0 WHERE platform=? AND ad_id=?",
                                [(platform, x) for x in stopped])
        self.db.commit()
        return {"new": sorted(seen - prev) if prev else [], "stopped": sorted(stopped),
                "active": len(seen)}

    def save_creators(self, creators: list[Creator], today: date):
        for c in creators:
            self.db.execute(
                "INSERT OR IGNORE INTO creators VALUES (?,?,?,?,?,?)",
                (c.platform, c.handle, c.brand, c.trust, today.isoformat(), json.dumps(c.__dict__)))
        self.db.commit()

    def log_calls(self, customer: str, calls):
        self.db.executemany("INSERT INTO calls (customer, endpoint_id, params, status, cost_usd, call_id) "
                            "VALUES (?,?,?,?,?,?)",
                            [(customer, c.endpoint_id, json.dumps(c.params), c.status, c.cost_usd,
                              c.call_id) for c in calls])
        self.db.commit()

    def history(self, platform: str, ad_id: str) -> list[tuple]:
        return list(self.db.execute(
            "SELECT seen_on, rank, duplicates, plays FROM sightings WHERE platform=? AND ad_id=? "
            "ORDER BY seen_on", (platform, ad_id)))
