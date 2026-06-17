#!/usr/bin/env python3
"""
run_research.py — Orchestrator der Research-Pipeline (Content-Engine Strang B1).

Klammer um die Quell-Module + die Synthese:
  alle sources/*.fetch() -> merge+dedup -> trends/YYYY-MM-DD.signals.json
  -> idea_synth.run() -> ideas/YYYY-MM-DD.md + .json

Robustheit (hartes Spec-Prinzip): eine kaputte/leere Quelle reisst die anderen
NICHT — jede fetch() läuft in try, Totalausfall = [] und ein stderr-Hinweis.

Lauf:    python3 run_research.py [--date YYYY-MM-DD] [--no-synth]
Selftest: python3 run_research.py --selftest   (Stub-Quellen, offline, kein Gemini)
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "sources"))

# Pfad-Wurzel identisch zu idea_synth (CONTENT_ROUTINE_DIR-Override respektieren),
# damit der Orchestrator dahin schreibt, wo idea_synth liest.
_BASE = Path(os.environ.get("CONTENT_ROUTINE_DIR",
                            Path.home() / ".nova" / "content-routine"))
_TRENDS_DIR = _BASE / "trends"


def _today() -> str:
    return dt.date.today().strftime("%Y-%m-%d")


def _load_sources() -> "list[tuple[str, callable]]":
    """Quell-Registry. Import isoliert — fehlt ein Modul, fällt nur diese Quelle weg."""
    out = []
    for name in ("youtube", "hackernews", "google_trends", "tiktok_cc"):
        try:
            mod = __import__(name)
            out.append((name, mod.fetch))
        except Exception as e:  # noqa: BLE001
            print(f"  ⚠ Quelle {name} nicht ladbar: {e}", file=sys.stderr)
    return out


def collect(sources: "list[tuple[str, callable]]") -> "list[dict]":
    """Ruft jede fetch() robust auf, sammelt alle Signals."""
    all_sig: list[dict] = []
    for name, fn in sources:
        try:
            sig = fn() or []
            print(f"  ▶ {name}: {len(sig)} Signale", file=sys.stderr)
            all_sig.extend(sig)
        except Exception as e:  # noqa: BLE001 — Quelle darf Pipeline nicht killen
            print(f"  ⚠ {name} fetch fehlgeschlagen: {e} → übersprungen", file=sys.stderr)
    return all_sig


def merge_dedup(signals: "list[dict]") -> "list[dict]":
    """Dedup by (source, term) — höchster value gewinnt. Sortiert nach value desc."""
    best: dict[tuple, dict] = {}
    for s in signals:
        key = (s.get("source"), s.get("term"))
        if key not in best or s.get("value", 0) > best[key].get("value", 0):
            best[key] = s
    return sorted(best.values(), key=lambda s: -s.get("value", 0))


def write_signals(signals: "list[dict]", date_str: str) -> Path:
    _TRENDS_DIR.mkdir(parents=True, exist_ok=True)
    path = _TRENDS_DIR / f"{date_str}.signals.json"
    path.write_text(json.dumps(signals, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def run(date_str: "str | None" = None, do_synth: bool = True,
        sources: "list[tuple[str, callable]] | None" = None) -> int:
    date_str = date_str or _today()
    sources = sources if sources is not None else _load_sources()
    raw = collect(sources)
    signals = merge_dedup(raw)
    path = write_signals(signals, date_str)
    print(f"✅ {len(signals)} Signale → {path}")
    if not signals:
        print("  ⚠ keine Signale (alle Quellen leer/geblockt) — Synthese übersprungen", file=sys.stderr)
        return 0
    if do_synth:
        import idea_synth
        return idea_synth.run(date_str)
    return 0


# ---------------------------------------------------------------------------
class TestRunResearch(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.mkdtemp()
        global _TRENDS_DIR
        self._orig = _TRENDS_DIR
        _TRENDS_DIR = Path(self._tmp) / "trends"

    def tearDown(self):
        global _TRENDS_DIR
        _TRENDS_DIR = self._orig

    def test_merge_dedup_keeps_highest(self):
        sig = [
            {"source": "youtube", "term": "a", "value": 10},
            {"source": "youtube", "term": "a", "value": 50},
            {"source": "google_trends", "term": "a", "value": 5},
        ]
        out = merge_dedup(sig)
        self.assertEqual(len(out), 2, "dedup auf (source,term)")
        yt = [s for s in out if s["source"] == "youtube"][0]
        self.assertEqual(yt["value"], 50, "höchster value gewinnt")
        print("  ✅ merge_dedup: (source,term)-Dedup + höchster value")

    def test_orchestration_with_stub_sources(self):
        """Stub-Quellen (eine wirft) → signals.json wird geschrieben, kein Crash."""
        def good():
            return [{"source": "youtube", "niche": None, "term": "claude code",
                     "metric": "velocity", "value": 40000, "unit": "views_per_day",
                     "region": "GLOBAL", "evidence_url": "https://youtu.be/x",
                     "captured_at": "2026-06-17T08:00:00Z"}]
        def broken():
            raise RuntimeError("Quelle kaputt")
        def empty():
            return []
        rc = run("2026-06-17", do_synth=False,
                 sources=[("good", good), ("broken", broken), ("empty", empty)])
        self.assertEqual(rc, 0)
        path = _TRENDS_DIR / "2026-06-17.signals.json"
        self.assertTrue(path.exists(), "signals.json geschrieben")
        data = json.loads(path.read_text())
        self.assertEqual(len(data), 1, "nur das gute Signal, broken/empty geschluckt")
        print("  ✅ orchestration: kaputte Quelle geschluckt, signals.json korrekt")

    def test_empty_all_sources_no_synth_no_crash(self):
        rc = run("2026-06-17", do_synth=True, sources=[("empty", lambda: [])])
        self.assertEqual(rc, 0, "leere Pipeline → rc 0, Synthese sauber übersprungen")
        print("  ✅ orchestration: alle Quellen leer → kein Crash, keine Synthese")


if __name__ == "__main__":
    if "--selftest" in sys.argv or "--test" in sys.argv:
        sys.argv = [sys.argv[0]]
        unittest.main(verbosity=2, exit=False)
        print("\n=== run_research.py L3 Selftest ===")
        sys.exit(0)
    ap = argparse.ArgumentParser(description="run_research — Research-Pipeline-Orchestrator")
    ap.add_argument("--date", help="YYYY-MM-DD (default: heute)")
    ap.add_argument("--no-synth", action="store_true", help="nur Signale sammeln, keine Ideen")
    args = ap.parse_args()
    sys.exit(run(args.date, do_synth=not args.no_synth))
