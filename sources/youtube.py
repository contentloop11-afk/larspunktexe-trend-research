#!/usr/bin/env python3
"""
youtube.py — YouTube-Velocity-Quelle fürs Signal-Kontrakt (Strang B1).

Hebt das bestehende research_head.scan() auf fetch(niches)->list[Signal].
Die separate .md-Ausgabe von research_head bleibt unangetastet — das hier ist
der maschinen-lesbare Pfad in den Orchestrator (run_research.py).

Signal = {source, niche, term, metric, value, unit, region, evidence_url, captured_at}
Robust: eine kaputte Suche reisst die anderen nicht — fetch() gibt im Zweifel [].

Lauf:  python3 sources/youtube.py --selftest
"""
from __future__ import annotations
import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

# research_head liegt eine Ebene über sources/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from research_head import NICHES, scan, PER_KEYWORD, TOP_PER_NICHE  # noqa: E402


def _utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(niches: "dict[str, list[str]] | None" = None,
          per_keyword: int = PER_KEYWORD) -> "list[dict]":
    """list[Signal] aus YT-Velocity (Views/Tag, frisch). Nie raise — [] bei Totalausfall."""
    niches = niches or NICHES
    captured = _utcnow()
    out: list[dict] = []
    for niche, kws in niches.items():
        rows: list[dict] = []
        for kw in kws:
            try:
                rows += scan(kw, per_keyword)
            except Exception as e:  # noqa: BLE001 — eine Suche darf die Quelle nicht killen
                print(f"  ⚠ youtube scan failed [{kw}]: {e}", file=sys.stderr)
        seen = {r["id"]: r for r in rows}  # dedup by video id
        top = sorted(seen.values(), key=lambda r: -r["velocity"])[:TOP_PER_NICHE]
        for r in top:
            out.append({
                "source": "youtube",
                "niche": niche,
                "term": r["title"],
                "metric": "velocity",
                "value": r["velocity"],
                "unit": "views_per_day",
                "region": "GLOBAL",
                "evidence_url": f"https://youtu.be/{r['id']}",
                "captured_at": captured,
            })
    return out


# ---------------------------------------------------------------------------
class TestYouTubeSource(unittest.TestCase):
    _SAMPLE = [{"views": 120000, "age": 3, "velocity": 40000, "title": "Claude AI Tutorial",
                "id": "abc123", "channel": "SomeChan", "kw": "claude ai tutorial"}]

    def test_fetch_returns_wellformed_signals(self):
        """Gemockter scan() → wohlgeformte Signals mit allen Kontrakt-Feldern."""
        with mock.patch(f"{__name__}.scan", return_value=self._SAMPLE):
            sig = fetch({"KI-Tools & Workflows": ["claude ai tutorial"]})
        self.assertTrue(sig, "mind. 1 Signal erwartet")
        s = sig[0]
        for k in ("source", "niche", "term", "metric", "value", "unit", "region",
                  "evidence_url", "captured_at"):
            self.assertIn(k, s)
        self.assertEqual(s["source"], "youtube")
        self.assertEqual(s["metric"], "velocity")
        self.assertEqual(s["value"], 40000)
        self.assertTrue(s["evidence_url"].startswith("https://youtu.be/"))
        print("  ✅ youtube: wohlgeformte Signals")

    def test_fetch_never_raises_on_scan_error(self):
        """scan() wirft → fetch() schluckt es und liefert [] statt Crash."""
        with mock.patch(f"{__name__}.scan", side_effect=RuntimeError("yt-dlp kaputt")):
            sig = fetch({"KI-Tools & Workflows": ["x"]})
        self.assertEqual(sig, [])
        print("  ✅ youtube: kein Crash bei scan-Fehler")


if __name__ == "__main__":
    if "--selftest" in sys.argv or "--test" in sys.argv:
        sys.argv = [sys.argv[0]]
        unittest.main(verbosity=2, exit=False)
        print("\n=== youtube.py L3 Selftest ===")
        sys.exit(0)
    # Default: echten Fetch laufen + Signals auf stdout (Debug)
    import json
    print(json.dumps(fetch(), ensure_ascii=False, indent=2))
