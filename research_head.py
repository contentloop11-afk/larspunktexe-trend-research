#!/usr/bin/env python3
"""
research_head — "Was nehme ich auf?" Phase 2 der Content-Routine.

Scannt Lars' Nischen auf YouTube nach High-Velocity-Videos (Views/Tag) — das Signal,
was GERADE zieht. Nutzt yt-dlp (kein API-Key nötig, robuster als pytrends).
YouTube Data API kommt additiv dazu, sobald Lars den Key gibt.

Output: ~/Studio/active/content-routine/trends/YYYY-MM-DD.md — Velocity-Liste pro Nische.
Später: Nova pusht die Top-Treffer via Telegram als Aufnahme-Vorschläge.

Lauf: python3 research_head.py [--niche "KI-Tools & Workflows"] [--per-keyword N]
Verifikation: echte trends-Datei mit sortierten Velocity-Werten.
"""
from __future__ import annotations
import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

# Lars' Content-Winkel → Such-Keywords (editierbar)
# Englische Keywords für globale Trend-Signale — Lars erstellt dt. Content zum selben Thema
NICHES = {
    "KI-Tools & Workflows": ["ai workflow tutorial 2025", "claude ai tutorial", "ai tools productivity"],
    "Behind-the-Creator":   ["video editing workflow", "davinci resolve tips 2025"],
    "Nova / KI-Hive":       ["ai agents tutorial", "build ai assistant claude"],
    "ADHS-Creator":         ["adhd productivity", "adhd content creator tips"],
}
PER_KEYWORD = 6
MAX_AGE_DAYS = 120          # nur frisches Material — alte Evergreens raus
TOP_PER_NICHE = 8
OUT_DIR = Path.home() / ".nova" / "content-routine" / "trends"


def scan(keyword: str, n: int) -> list[dict]:
    cmd = ["yt-dlp", f"ytsearch{n}:{keyword}", "--print",
           "%(view_count)s|%(upload_date)s|%(title)s|%(id)s|%(channel)s",
           "--no-warnings", "--quiet", "--socket-timeout", "20"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=180).stdout
    except subprocess.TimeoutExpired:
        print(f"  ⚠ Timeout: {keyword}", file=sys.stderr)
        return []
    today = dt.date.today()
    rows = []
    for line in out.splitlines():
        parts = line.split("|", 4)
        if len(parts) < 5:
            continue
        views_s, date_s, title, vid, chan = parts
        try:
            views = int(views_s)
            d = dt.datetime.strptime(date_s, "%Y%m%d").date()
        except ValueError:
            continue
        age = max(1, (today - d).days)
        if age > MAX_AGE_DAYS:
            continue
        rows.append({"views": views, "age": age, "velocity": views // age,
                     "title": title, "id": vid, "channel": chan, "kw": keyword})
    return rows


def render(results: dict[str, list[dict]], now: dt.datetime) -> str:
    out = [f"# Trend-Velocity — {now:%Y-%m-%d %H:%M}",
           "",
           "_Was gerade zieht (Views/Tag, frisch < 120 Tage). Quelle: YouTube via yt-dlp, kein Key._",
           "_Hoher Velocity-Wert = frisch UND stark = heißes Format/Thema zum Nachbauen._", ""]
    for niche, rows in results.items():
        out.append(f"## {niche}")
        if not rows:
            out.append("_(nichts Frisches gefunden — Keywords prüfen)_\n")
            continue
        out.append("| Velocity/Tag | Views | Alter | Titel | Channel |")
        out.append("|---:|---:|---:|---|---|")
        for r in rows:
            out.append(f"| **{r['velocity']:,}** | {r['views']:,} | {r['age']}d "
                       f"| [{r['title'][:55]}](https://youtu.be/{r['id']}) | {r['channel'][:22]} |")
        out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--niche", help="nur eine Nische scannen")
    ap.add_argument("--per-keyword", type=int, default=PER_KEYWORD)
    args = ap.parse_args()

    niches = {args.niche: NICHES[args.niche]} if args.niche and args.niche in NICHES else NICHES
    now = dt.datetime.now()
    results = {}
    for niche, kws in niches.items():
        print(f"▶ {niche} …", file=sys.stderr)
        rows = []
        for kw in kws:
            rows += scan(kw, args.per_keyword)
        seen = {r["id"]: r for r in rows}  # dedup by video id
        results[niche] = sorted(seen.values(), key=lambda r: -r["velocity"])[:TOP_PER_NICHE]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUT_DIR / f"{now:%Y-%m-%d}.md"
    out_file.write_text(render(results, now), encoding="utf-8")
    print(f"✅ {out_file}")
    for niche, rows in results.items():
        if rows:
            top = rows[0]
            print(f"   {niche}: Top = {top['velocity']:,}/Tag „{top['title'][:45]}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
