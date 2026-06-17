#!/usr/bin/env python3
"""
idea_synth — larspunktexe Content-Engine Synthese-Schicht.

Input:  trends/YYYY-MM-DD.signals.json  (list[Signal], Spec §Signal-Kontrakt)
Output: ideas/YYYY-MM-DD.md  (menschenlesbar, fürs Briefing)
        ideas/YYYY-MM-DD.json (maschinenlesbar, je Idee ein Objekt)

Wie:    Gemini Flash via REST (kein SDK nötig, kein Extra-Package ausser requests).
        Gleicher Stack wie nova_hybrid.py.

Idea-Schema:
  {
    "thema":        str,   // worum es geht (kompakt, 1 Zeile)
    "warum_jetzt":  str,   // welches Signal rechtfertigt die Idee
    "winkel":       str,   // Lars' spezifischer Blickwinkel / Aufhänger
    "format_hook":  str,   // Formatvorschlag + erster Satz / Hook
    "quell_signale": [str] // source+term der stärksten Signale
  }

Lauf:
  python3 idea_synth.py [--date YYYY-MM-DD] [--signals path/to/signals.json]
  python3 idea_synth.py --selftest

Verifikation:
  L3: Selftest mit Sample-Fixture → 2-3 wohlgeformte Ideen.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import textwrap
import unittest
from pathlib import Path
from typing import Any

try:
    import requests as _req
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

# ── Pfade ──────────────────────────────────────────────────────────────────────
_BASE = Path(os.environ.get("CONTENT_ROUTINE_DIR",
                             Path.home() / ".nova" / "content-routine"))
_TRENDS_DIR = _BASE / "trends"
_IDEAS_DIR  = _BASE / "ideas"

# ── Gemini Config ──────────────────────────────────────────────────────────────
_API_KEY = os.environ.get("GEMINI_API_KEY", "")
_MODEL   = os.environ.get("GEMINI_SYNTH_MODEL", "gemini-2.5-flash")
_GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/{_MODEL}"
    f":generateContent?key={_API_KEY}"
)

# ── Lars-Kontext (für Prompt-Personalisierung) ─────────────────────────────────
_LARS_CONTEXT = """
Lars erstellt deutschsprachigen Video-Content auf YouTube/TikTok/Instagram.
Nischen: KI-Tools & Workflows, ADHS-Creator, Behind-the-Creator (Editing/Workflows), Nova/KI-Hive.
Stil: direkt, echt, humorvoll — KEIN Hype-Bro-Tone.
Zielgruppe: deutschsprachige Creator, Solopreneure, Techies.
Format: Talking-Head mit B-Roll, 60-90s Reels ODER 8-15min YouTube Deep-Dives.
""".strip()

_SYSTEM_PROMPT = f"""
Du bist ein Content-Strategie-Assistent für {_LARS_CONTEXT}

Du bekommst eine Liste von Trend-Signalen als JSON. Destilliere daraus 2-3 konkrete,
aufnehmbare Video-Ideen für Lars.

WICHTIG:
- Globale (GLOBAL) Signale → zeigen was gerade viral geht → Lars macht DEUTSCHEN Content dazu
- DE-Signale → direkt relevant für Lars' deutschsprachiges Publikum
- Kombinierende Ideen (YT-Velocity + Google-Rising + TikTok-CC) werden bevorzugt
- Kein Blabla — konkret, umsetzbar, heute aufnehmbar

Antworte mit einem JSON-Array, exakt 2-3 Objekte:
[
  {{
    "thema": "kompakter Titel der Video-Idee (max 70 Zeichen)",
    "warum_jetzt": "1-2 Sätze: welches Signal zeigt Momentum, warum gerade jetzt",
    "winkel": "Lars' spezifischer Aufhänger / Perspektive / persönlicher Twist",
    "format_hook": "Formatvorschlag (z.B. '9min YouTube Deep-Dive') + erster Satz des Videos",
    "quell_signale": ["source:term — z.B. youtube:claude ai tutorial", "google_trends:claude code"]
  }}
]
quell_signale sind einfache Strings im Format 'source:term', keine Objekte.
""".strip()


# ── Gemini-Aufruf ──────────────────────────────────────────────────────────────

def _call_gemini(signals: list[dict]) -> list[dict]:
    """Ruft Gemini Flash auf und parst die JSON-Antwort. Wirft bei Fehler."""
    if not _HAS_REQUESTS:
        raise RuntimeError("requests nicht installiert: pip install requests")

    signals_json = json.dumps(signals, ensure_ascii=False, indent=2)
    user_msg = f"Trend-Signale:\n```json\n{signals_json}\n```"

    payload = {
        "system_instruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 4096,
            "responseMimeType": "application/json",
        },
    }

    r = _req.post(_GEMINI_URL, json=payload, timeout=60)
    r.raise_for_status()
    raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    ideas = json.loads(raw)
    if not isinstance(ideas, list) or len(ideas) < 2:
        raise ValueError(f"Gemini hat kein valides Array mit ≥2 Ideen geliefert: {raw[:200]}")
    return ideas[:3]  # max 3


# ── Render: list[Idea] → Markdown ─────────────────────────────────────────────

def _render_md(ideas: list[dict], date_str: str, signals: list[dict]) -> str:
    lines = [
        f"# Content-Ideen — {date_str}",
        "",
        f"_Generiert aus {len(signals)} Trend-Signalen via Gemini Flash._",
        "_Aufnehmbar heute. Winkel: Lars' Perspektive für deutschsprachiges Pub._",
        "",
    ]
    for i, idea in enumerate(ideas, 1):
        lines += [
            f"## Idee {i} — {idea.get('thema', '?')}",
            "",
            f"**Warum jetzt:** {idea.get('warum_jetzt', '')}",
            "",
            f"**Lars' Winkel:** {idea.get('winkel', '')}",
            "",
            f"**Format / Hook:** {idea.get('format_hook', '')}",
            "",
        ]
        quellen = idea.get("quell_signale") or []
        if quellen:
            lines.append(f"_Quell-Signale: {' · '.join(quellen)}_")
            lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# ── Haupt-Funktion ─────────────────────────────────────────────────────────────

def synthesize(signals: list[dict], date_str: str | None = None) -> list[dict]:
    """
    Destilliert list[Signal] → list[Idea] via Gemini Flash.
    Gibt immer eine Liste zurück — [] bei Fehler.
    """
    if not signals:
        print("  ⚠ idea_synth: keine Signale übergeben — nichts zu synthetisieren",
              file=sys.stderr)
        return []
    try:
        ideas = _call_gemini(signals)
        print(f"  ✅ idea_synth: {len(ideas)} Ideen generiert", file=sys.stderr)
        return ideas
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ idea_synth: Gemini-Aufruf fehlgeschlagen ({exc})", file=sys.stderr)
        return []


def run(date_str: str | None = None, signals_path: Path | None = None) -> int:
    """Lädt signals.json, ruft synthesize(), schreibt ideas/*.md + *.json."""
    today = date_str or dt.date.today().isoformat()

    if signals_path is None:
        signals_path = _TRENDS_DIR / f"{today}.signals.json"

    if not signals_path.exists():
        print(f"✗ Kein Signals-File: {signals_path}", file=sys.stderr)
        return 1

    signals = json.loads(signals_path.read_text(encoding="utf-8"))
    print(f"▶ idea_synth: {len(signals)} Signale aus {signals_path.name}", file=sys.stderr)

    ideas = synthesize(signals, today)
    if not ideas:
        print("✗ Keine Ideen generiert", file=sys.stderr)
        return 1

    _IDEAS_DIR.mkdir(parents=True, exist_ok=True)
    md_path   = _IDEAS_DIR / f"{today}.md"
    json_path = _IDEAS_DIR / f"{today}.json"

    md_path.write_text(_render_md(ideas, today, signals), encoding="utf-8")
    json_path.write_text(
        json.dumps(ideas, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    print(f"✅ {md_path}")
    print(f"✅ {json_path}")
    return 0


# ── L3 Selftest ───────────────────────────────────────────────────────────────

SAMPLE_FIXTURE = [
    {"source": "youtube", "niche": "KI-Tools & Workflows", "term": "claude ai tutorial",
     "metric": "velocity", "value": 71000, "unit": "views_per_day",
     "region": "GLOBAL", "evidence_url": "https://youtu.be/x",
     "captured_at": "2026-06-17T08:00:00Z"},
    {"source": "google_trends", "niche": "KI-Tools & Workflows", "term": "claude code",
     "metric": "rising", "value": 250, "unit": "rising_pct",
     "region": "DE", "evidence_url": None,
     "captured_at": "2026-06-17T08:00:00Z"},
    {"source": "tiktok_cc", "niche": None, "term": "#aiworkflow",
     "metric": "cc_rank", "value": 12, "unit": "rank",
     "region": "DE", "evidence_url": None,
     "captured_at": "2026-06-17T08:00:00Z"},
]

_REQUIRED_IDEA_KEYS = {"thema", "warum_jetzt", "winkel", "format_hook", "quell_signale"}


class TestIdeaSynth(unittest.TestCase):

    def test_synthesize_with_fixture(self):
        """L3: Echter Gemini-Aufruf mit Sample-Fixture → 2-3 wohlgeformte Ideen."""
        ideas = synthesize(SAMPLE_FIXTURE, "2026-06-17")
        self.assertIsInstance(ideas, list,
                              "synthesize() muss list zurückgeben")
        self.assertGreaterEqual(len(ideas), 2,
                                f"Erwartet ≥2 Ideen, bekam {len(ideas)}")
        self.assertLessEqual(len(ideas), 3,
                             f"Erwartet ≤3 Ideen, bekam {len(ideas)}")
        for idx, idea in enumerate(ideas):
            with self.subTest(idea_index=idx):
                self.assertIsInstance(idea, dict, "Jede Idee muss ein dict sein")
                for key in _REQUIRED_IDEA_KEYS:
                    self.assertIn(key, idea, f"Schlüssel {key!r} fehlt in Idee {idx}")
                self.assertIsInstance(idea["thema"], str)
                self.assertTrue(idea["thema"].strip(), "thema darf nicht leer sein")
                self.assertIsInstance(idea["quell_signale"], list)

    def test_render_md(self):
        """_render_md produziert valides Markdown mit Ideen-Headings."""
        stub = [
            {"thema": "Test-Idee", "warum_jetzt": "weil", "winkel": "mein Winkel",
             "format_hook": "60s Reel", "quell_signale": ["youtube:test"]},
        ]
        md = _render_md(stub, "2026-06-17", SAMPLE_FIXTURE)
        self.assertIn("# Content-Ideen", md)
        self.assertIn("Test-Idee", md)
        self.assertIn("youtube:test", md)

    def test_synthesize_empty_returns_empty(self):
        """Bei leerer Signal-Liste: [] zurück, kein Crash."""
        result = synthesize([])
        self.assertEqual(result, [])


if __name__ == "__main__":
    if "--selftest" in sys.argv or "--test" in sys.argv:
        sys.argv = [sys.argv[0]]
        print("=== idea_synth.py L3 Selftest ===")
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromTestCase(TestIdeaSynth)
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)

    ap = argparse.ArgumentParser(description="idea_synth — Trend-Signale → Video-Ideen")
    ap.add_argument("--date", help="YYYY-MM-DD (default: heute)")
    ap.add_argument("--signals", help="Pfad zu signals.json (override)")
    args = ap.parse_args()
    signals_path = Path(args.signals) if args.signals else None
    sys.exit(run(args.date, signals_path))
