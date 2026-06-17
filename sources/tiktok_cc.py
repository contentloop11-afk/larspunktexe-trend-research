#!/usr/bin/env python3
"""
TikTok-Creative-Center-Quelle — larspunktexe Content-Engine.

FEASIBILITY-STATUS: BLOCKED
TikTok CC Trending-Hashtag-Endpoints erfordern Login/Session-Auth.
Alle getesteten Endpunkte geben code=40101 "no permission" zurück.
Details: docs/specs/FEASIBILITY-tiktok-cc.md

Signal-Kontrakt (hartes Interface):
  fetch() -> list[Signal]  # gibt immer [] zurück — kein Crash

Wenn TikTok CC irgendwann ein öffentliches API oder ein Login-Flow
ohne Selenium eingebaut wird, ist hier der richtige Ort.
"""
from __future__ import annotations

import sys
import unittest

_BLOCKED_MSG = (
    "tiktok_cc: Endpoint erfordert Login (40101 no permission) — "
    "Quelle blocked, liefert []. Siehe FEASIBILITY-tiktok-cc.md"
)


def fetch() -> list[dict]:
    """
    Gibt IMMER [] zurück. TikTok Creative Center ist ohne Auth nicht erreichbar.
    Kein Crash, damit die Pipeline mit anderen Quellen weiterläuft.
    """
    print(f"  ⚠ {_BLOCKED_MSG}", file=sys.stderr)
    return []


# ── L3 Selftest (dokumentierter Block) ────────────────────────────────────────

class TestTikTokCC(unittest.TestCase):

    def test_fetch_returns_empty_list(self):
        """fetch() muss [] liefern — nie eine Exception, nie echte Daten."""
        result = fetch()
        self.assertIsInstance(result, list)
        self.assertEqual(result, [],
                         "tiktok_cc ist geblockt — muss sauber [] zurückgeben")

    def test_fetch_never_raises(self):
        """fetch() darf niemals eine Exception werfen."""
        try:
            fetch()
        except Exception as exc:  # noqa: BLE001
            self.fail(f"fetch() hat unerwartet eine Exception geworfen: {exc}")


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv or "--test" in sys.argv:
        sys.argv = [sys.argv[0]]
        print("=== tiktok_cc.py L3 Selftest (dokumentierter Block) ===")
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestTikTokCC)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)
    else:
        import json
        signals = fetch()
        print(json.dumps(signals, indent=2))
