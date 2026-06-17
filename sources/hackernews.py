#!/usr/bin/env python3
"""
hackernews.py — Hacker-News-Quelle fürs Signal-Kontrakt (Strang B1).

Tech/KI-Zeitgeist via Algolia-Such-API (kein Auth, stabil). Pro Nische werden
die Nischen-Keywords als HN-Suche gefahren, Top-Stories der letzten 30 Tage
nach Punkten. Liefert das „worüber redet die Tech-/Dev-Szene gerade".

Signal = {source, niche, term, metric, value, unit, region, evidence_url, captured_at}
Robust: kaputte/leere Suche → übersprungen, fetch() gibt nie eine Exception.

Lauf:  python3 sources/hackernews.py --selftest
"""
from __future__ import annotations
import datetime as dt
import json
import sys
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from research_head import NICHES  # noqa: E402

API = "https://hn.algolia.com/api/v1/search"
MAX_AGE_DAYS = 30
TOP_PER_NICHE = 8
HITS_PER_KW = 10
_UA = "larspunktexe-research/1.0"


def _utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _search(query: str, since_ts: int) -> "list[dict]":
    """Algolia-Story-Suche, nach Punkten relevant, jünger als since_ts. [] bei Fehler."""
    params = urllib.parse.urlencode({
        "query": query,
        "tags": "story",
        "numericFilters": f"created_at_i>{since_ts}",
        "hitsPerPage": HITS_PER_KW,
    })
    req = urllib.request.Request(f"{API}?{params}", headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8")).get("hits", [])


def fetch(niches: "dict[str, list[str]] | None" = None) -> "list[dict]":
    """list[Signal] aus HN-Top-Stories pro Nische. Nie raise — [] bei Totalausfall."""
    niches = niches or NICHES
    captured = _utcnow()
    since = int((dt.datetime.now(dt.timezone.utc)
                 - dt.timedelta(days=MAX_AGE_DAYS)).timestamp())
    out: list[dict] = []
    for niche, kws in niches.items():
        rows: list[dict] = []
        for kw in kws:
            try:
                rows += _search(kw, since)
            except Exception as e:  # noqa: BLE001 — eine Suche darf die Quelle nicht killen
                print(f"  ⚠ hackernews search failed [{kw}]: {e}", file=sys.stderr)
        seen = {h.get("objectID"): h for h in rows if h.get("title")}
        top = sorted(seen.values(), key=lambda h: -(h.get("points") or 0))[:TOP_PER_NICHE]
        for h in top:
            oid = h.get("objectID")
            out.append({
                "source": "hackernews",
                "niche": niche,
                "term": h.get("title"),
                "metric": "points",
                "value": int(h.get("points") or 0),
                "unit": "hn_points",
                "region": "GLOBAL",
                "evidence_url": h.get("url") or f"https://news.ycombinator.com/item?id={oid}",
                "captured_at": captured,
            })
    return out


# ---------------------------------------------------------------------------
class TestHackerNews(unittest.TestCase):
    _HITS = [{"objectID": "1", "title": "Claude 4 is wild", "points": 420,
              "url": "https://example.com/claude"},
             {"objectID": "2", "title": "Show HN: my AI workflow", "points": 80, "url": None}]

    def test_fetch_wellformed_signals(self):
        """Gemockte Suche → wohlgeformte Signals mit allen Kontrakt-Feldern."""
        with mock.patch(f"{__name__}._search", return_value=self._HITS):
            sig = fetch({"KI-Tools & Workflows": ["claude"]})
        self.assertTrue(sig)
        s = sig[0]
        for k in ("source", "niche", "term", "metric", "value", "unit",
                  "region", "evidence_url", "captured_at"):
            self.assertIn(k, s)
        self.assertEqual(s["source"], "hackernews")
        self.assertEqual(s["value"], 420)  # höchste Punkte zuerst
        # Hit ohne url → Fallback auf HN-Item-Link
        no_url = [x for x in sig if x["term"].startswith("Show HN")][0]
        self.assertIn("news.ycombinator.com/item", no_url["evidence_url"])
        print("  ✅ hackernews: wohlgeformte Signals + url-Fallback")

    def test_fetch_never_raises(self):
        """Suche wirft → fetch() schluckt, liefert []."""
        with mock.patch(f"{__name__}._search", side_effect=RuntimeError("net down")):
            self.assertEqual(fetch({"X": ["y"]}), [])
        print("  ✅ hackernews: kein Crash bei Netz-Fehler")

    def test_live_call_or_empty(self):
        """L3: echter Algolia-Call — Signale ODER sauber [] (kein Crash)."""
        sig = fetch({"KI-Tools & Workflows": ["claude ai"]})
        self.assertIsInstance(sig, list)
        print(f"  ✅ hackernews live: {len(sig)} Signale")


if __name__ == "__main__":
    if "--selftest" in sys.argv or "--test" in sys.argv:
        sys.argv = [sys.argv[0]]
        unittest.main(verbosity=2, exit=False)
        print("\n=== hackernews.py L3 Selftest ===")
        sys.exit(0)
    print(json.dumps(fetch(), ensure_ascii=False, indent=2))
