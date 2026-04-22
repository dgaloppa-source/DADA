#!/usr/bin/env python3
"""
yt_research.py — Ricerca YouTube e output URL per NotebookLM.

Utilizza yt-dlp (se disponibile) oppure l'API pubblica di YouTube
per trovare i video più recenti su un argomento e restituire gli URL.

Uso:
  python3 yt_research.py --query "AI 2025" --max 25
  python3 yt_research.py --query "AI 2025" --max 25 --output urls.txt
  python3 yt_research.py --query "AI 2025" --max 25 --json
"""

import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request


def search_via_ytdlp(query: str, max_results: int) -> list[dict]:
    """Cerca tramite yt-dlp se disponibile."""
    try:
        result = subprocess.run(
            [
                "yt-dlp",
                f"ytsearch{max_results}:{query}",
                "--print", "%(id)s\t%(title)s\t%(uploader)s\t%(upload_date)s",
                "--no-playlist",
                "--quiet",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            return []

        videos = []
        for line in result.stdout.strip().splitlines():
            parts = line.split("\t")
            if len(parts) >= 1:
                vid_id = parts[0].strip()
                title = parts[1].strip() if len(parts) > 1 else vid_id
                uploader = parts[2].strip() if len(parts) > 2 else ""
                date = parts[3].strip() if len(parts) > 3 else ""
                videos.append({
                    "id": vid_id,
                    "url": f"https://www.youtube.com/watch?v={vid_id}",
                    "title": title,
                    "uploader": uploader,
                    "date": date,
                })
        return videos
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []


def search_via_scrape(query: str, max_results: int) -> list[dict]:
    """Fallback: usa l'endpoint di ricerca pubblica di YouTube."""
    encoded = urllib.parse.quote(query)
    url = (
        f"https://www.youtube.com/results?search_query={encoded}"
        f"&sp=CAI%253D"  # ordina per data
    )
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        sys.exit(f"Errore di rete durante la ricerca: {e}")

    import re
    pattern = r'"videoId":"([^"]{11})".*?"title":\{"runs":\[\{"text":"([^"]+)"'
    matches = re.findall(pattern, html)

    seen = set()
    videos = []
    for vid_id, title in matches:
        if vid_id not in seen:
            seen.add(vid_id)
            videos.append({
                "id": vid_id,
                "url": f"https://www.youtube.com/watch?v={vid_id}",
                "title": title,
                "uploader": "",
                "date": "",
            })
        if len(videos) >= max_results:
            break

    return videos


def search_youtube(query: str, max_results: int) -> list[dict]:
    videos = search_via_ytdlp(query, max_results)
    if not videos:
        print("yt-dlp non disponibile, uso metodo alternativo...", file=sys.stderr)
        videos = search_via_scrape(query, max_results)
    return videos[:max_results]


def main():
    parser = argparse.ArgumentParser(
        description="Cerca video YouTube recenti su un argomento"
    )
    parser.add_argument("--query", "-q", required=True, help="Argomento di ricerca")
    parser.add_argument("--max", "-n", type=int, default=25, help="Numero massimo video")
    parser.add_argument("--output", "-o", help="File di output (un URL per riga)")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="Output in formato JSON con metadati")
    args = parser.parse_args()

    print(f"Ricerca: {args.query!r} (max {args.max} video)...", file=sys.stderr)
    videos = search_youtube(args.query, args.max)

    if not videos:
        sys.exit("Nessun video trovato.")

    print(f"Trovati {len(videos)} video.", file=sys.stderr)

    if args.as_json:
        output = json.dumps(videos, indent=2, ensure_ascii=False)
    else:
        output = "\n".join(v["url"] for v in videos)

    if args.output:
        Path_obj = __import__("pathlib").Path(args.output)
        Path_obj.write_text(output + "\n", encoding="utf-8")
        print(f"Salvato in: {args.output}", file=sys.stderr)
    else:
        print(output)


if __name__ == "__main__":
    main()
