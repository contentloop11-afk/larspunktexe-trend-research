#!/usr/bin/env python3
"""
Google-Trends-Quelle für die larspunktexe Content-Engine.

Signal-Kontrakt (hartes Interface):
  fetch(niches: dict[str, list[str]]) -> list[Signal]

Signal = {
  "source": "google_trends",
  "niche":  str | None,
  "term":   str,
  "metric": "rising" | "top",
  "value":  int,      # pytrends-relativer Wert (0-100 für top, 0-1600+ für rising %)
  "unit":   "rising_pct" | "interest_score",
  "region": "DE",
  "evidence_url": None,
  "captured_at": ISO-8601-str
}

Robustheit:
  - Google rate-limitet aggressiv → exponentieller Retry (3x) mit Backoff.
  - Bei Block / Timeout / HTTP-Fehler: sauber [] zurück + stderr-Log.
  - KEINE unbehandelten Exceptions — Pipeline läuft weiter.
"""
from __future__ import annotations

import datetime as dt
import sys
import time
import unittest
from typing import Any
from unittest.mock import MagicMock, patch

# Nischen-Seeds: von research_head.py geerbt + erweiterbar
DEFAULT_NICHES: dict[str, list[str]] = {
    "KI-Tools & Workflows": ["claude code", "ai workflow", "ai tools 2025"],
    "Behind-the-Creator":   ["video editing tutorial", "davinci resolve"],
    "Nova / KI-Hive":       ["ai agents", "build ai assistant"],
    "ADHS-Creator":         ["adhd productivity", "adhs creator"],
}

GEO = "DE"
_RETRY_DELAYS = [4, 10]       # Sekunden zwischen Versuchen (gezähmt: war [5,15,40]=60s/Nische Hänger)
_NICHE_PACE = 3               # Sekunden Pause ZWISCHEN Nischen — Pacing gegen 429 statt Hämmern


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_signal(
    niche: str | None,
    term: str,
    metric: str,
    value: int,
    unit: str,
) -> dict[str, Any]:
    return {
        "source": "google_trends",
        "niche": niche,
        "term": term,
        "metric": metric,
        "value": value,
        "unit": unit,
        "region": GEO,
        "evidence_url": None,
        "captured_at": _now_iso(),
    }


def _fetch_one(pytrends_cls: Any, keywords: list[str], niche: str) -> list[dict]:
    """Einen pytrends-Call mit Retry+Backoff. Gibt [] bei dauerhaftem Fehler."""
    last_exc: Exception | None = None
    for attempt, delay in enumerate([0] + _RETRY_DELAYS):
        if delay:
            time.sleep(delay)
        try:
            pt = pytrends_cls(hl="de", tz=60, timeout=(10, 30))
            pt.build_payload(keywords[:5], geo=GEO, timeframe="now 7-d")

            signals: list[dict] = []

            # Rising queries
            related = pt.related_queries()
            for kw in keywords[:5]:
                df = related.get(kw, {}).get("rising")
                if df is not None and not df.empty:
                    for _, row in df.head(5).iterrows():
                        try:
                            val = int(row.get("value", 0))
                        except (TypeError, ValueError):
                            val = 0
                        signals.append(_build_signal(
                            niche, str(row.get("query", kw)),
                            "rising", val, "rising_pct",
                        ))

            # Top queries (Interesse-Score 0-100)
            for kw in keywords[:5]:
                df = related.get(kw, {}).get("top")
                if df is not None and not df.empty:
                    for _, row in df.head(5).iterrows():
                        try:
                            val = int(row.get("value", 0))
                        except (TypeError, ValueError):
                            val = 0
                        signals.append(_build_signal(
                            niche, str(row.get("query", kw)),
                            "top", val, "interest_score",
                        ))

            return signals

        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < len(_RETRY_DELAYS):
                print(
                    f"  ⚠ google_trends attempt {attempt + 1} failed "
                    f"({type(exc).__name__}: {exc}) – retry in {_RETRY_DELAYS[attempt] if attempt < len(_RETRY_DELAYS) else '?'}s",
                    file=sys.stderr,
                )

    print(
        f"  ✗ google_trends blocked/error for {keywords[:2]} "
        f"({type(last_exc).__name__}: {last_exc})",
        file=sys.stderr,
    )
    return []


def fetch(niches: dict[str, list[str]] | None = None) -> list[dict]:
    """
    Haupt-Entry-Point: gibt list[Signal] zurück.
    niches = {niche_name: [keyword, ...]} oder None → DEFAULT_NICHES.
    Gibt IMMER eine Liste zurück — niemals Exception.
    """
    try:
        from pytrends.request import TrendReq
    except ImportError:
        print("  ✗ google_trends: pytrends nicht installiert", file=sys.stderr)
        return []

    if niches is None:
        niches = DEFAULT_NICHES

    all_signals: list[dict] = []
    for i, (niche, keywords) in enumerate(niches.items()):
        if i:
            time.sleep(_NICHE_PACE)   # Pacing: nicht zwei Calls dicht hintereinander auf dieselbe IP
        print(f"  ▶ google_trends [{niche}] …", file=sys.stderr)
        signals = _fetch_one(TrendReq, keywords, niche)
        all_signals.extend(signals)
        if signals:
            print(f"    → {len(signals)} Signale", file=sys.stderr)

    return all_signals


# ── L3 Selftest ───────────────────────────────────────────────────────────────

class _MockDF:
    """Pandas-DataFrame-Mock für pytrends related_queries."""
    def __init__(self, rows: list[dict]):
        self._rows = rows
        self.empty = not rows

    def head(self, n: int) -> "_MockDF":
        return _MockDF(self._rows[:n])

    def iterrows(self):
        for i, row in enumerate(self._rows):
            yield i, row

    def get(self, key: str, default=None):
        if key == "query":
            return self._rows[0]["query"] if self._rows else default
        return default


class _MockRow(dict):
    def get(self, key, default=None):  # type: ignore[override]
        return super().get(key, default)


class TestGoogleTrends(unittest.TestCase):

    def _make_mock_related(self, kw: str) -> dict:
        rising_rows = [_MockRow({"query": f"{kw} rising A", "value": 250}),
                       _MockRow({"query": f"{kw} rising B", "value": 180})]
        top_rows    = [_MockRow({"query": f"{kw} top X", "value": 72}),
                       _MockRow({"query": f"{kw} top Y", "value": 65})]

        class _DF:
            def __init__(self, rows):
                self._rows = rows
                self.empty = not rows
            def head(self, n):
                return self.__class__(self._rows[:n])
            def iterrows(self):
                yield from enumerate(self._rows)

        return {
            "rising": _DF(rising_rows),
            "top":    _DF(top_rows),
        }

    def test_fetch_mocked_returns_signals(self):
        """Gemockter pytrends-Call → wohlgeformtes list[Signal]."""
        niche = "KI-Tools & Workflows"
        keywords = ["claude code", "ai workflow"]

        mock_pt_instance = MagicMock()
        mock_pt_instance.related_queries.return_value = {
            kw: self._make_mock_related(kw) for kw in keywords
        }

        with patch("pytrends.request.TrendReq", return_value=mock_pt_instance):
            signals = _fetch_one(
                lambda **_: mock_pt_instance,
                keywords,
                niche,
            )

        self.assertGreater(len(signals), 0, "Muss mindestens ein Signal liefern")
        for s in signals:
            with self.subTest(signal=s):
                self.assertEqual(s["source"], "google_trends")
                self.assertEqual(s["region"], "DE")
                self.assertIn(s["metric"], ("rising", "top"))
                self.assertIsInstance(s["value"], int)
                self.assertIn(s["unit"], ("rising_pct", "interest_score"))
                self.assertIn("captured_at", s)
                self.assertEqual(s["niche"], niche)

    def test_fetch_on_exception_returns_empty(self):
        """Bei Exception gibt _fetch_one [] zurück, kein Crash."""
        def boom(**_):
            raise RuntimeError("rate limited")

        signals = _fetch_one(boom, ["dummy"], "test-niche")
        self.assertEqual(signals, [])

    def test_fetch_public_api(self):
        """Echter Live-Call: entweder Signale oder sauber [] — kein Crash."""
        result = fetch({"KI-Tools & Workflows": ["claude code"]})
        self.assertIsInstance(result, list)
        for s in result:
            self.assertIn("source", s)
            self.assertEqual(s["source"], "google_trends")
        # Wir prüfen nur Typ + Schema, nicht Inhalt (kann leer sein bei Rate-Limit)


if __name__ == "__main__":
    if "--selftest" in sys.argv or "--test" in sys.argv:
        # L3 Selftest
        sys.argv = [sys.argv[0]]  # unittest mag keine unbekannten Args
        print("=== google_trends.py L3 Selftest ===")
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestGoogleTrends)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)
    else:
        # Direktaufruf: echter Fetch
        import json
        signals = fetch()
        print(json.dumps(signals, indent=2, ensure_ascii=False))
        print(f"\n✅ {len(signals)} Signale", file=sys.stderr)
