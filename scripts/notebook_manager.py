#!/usr/bin/env python3
"""
notebook_manager.py — Helper CLI per gestione avanzata NotebookLM.

Comandi:
  map            Salva mapping ID → nome notebook
  list-map       Mostra tutti i notebook mappati
  load-sources   Carica fonti da file (un URL/path per riga)
  wait-sources   Attende che tutte le fonti di un notebook siano READY
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

MAP_FILE = Path.home() / ".notebooklm" / "notebook_map.json"


def load_map() -> dict:
    if MAP_FILE.exists():
        return json.loads(MAP_FILE.read_text())
    return {}


def save_map(data: dict):
    MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    MAP_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_map(args):
    data = load_map()
    data[args.id] = args.name
    save_map(data)
    print(f"Mappato: {args.id[:8]}... → {args.name!r}")


def cmd_list_map(_args):
    data = load_map()
    if not data:
        print("Nessun notebook mappato.")
        return
    for nb_id, name in data.items():
        print(f"  {nb_id[:8]}...  {name}")


def run(cmd: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def cmd_load_sources(args):
    source_file = Path(args.file)
    if not source_file.exists():
        sys.exit(f"File non trovato: {source_file}")

    sources = [
        line.strip()
        for line in source_file.read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]

    if not sources:
        sys.exit("Nessuna fonte trovata nel file.")

    print(f"Caricamento di {len(sources)} fonte/i nel notebook {args.notebook[:8]}...")
    source_ids = []

    for i, src in enumerate(sources, 1):
        print(f"  [{i}/{len(sources)}] {src[:80]}...")
        cmd = ["notebooklm", "source", "add", src, "--notebook", args.notebook, "--json"]
        rc, out, err = run(cmd)
        if rc != 0:
            print(f"    ERRORE: {err}", file=sys.stderr)
            continue
        try:
            data = json.loads(out)
            sid = data.get("source_id", "?")
            source_ids.append(sid)
            print(f"    OK  source_id={sid[:8]}...")
        except json.JSONDecodeError:
            print(f"    Risposta: {out}")

    print(f"\nCaricate {len(source_ids)}/{len(sources)} fonti.")

    if args.wait and source_ids:
        print("Attendo elaborazione fonti...")
        _wait_sources(args.notebook, source_ids, args.timeout)

    return source_ids


def _wait_sources(notebook_id: str, source_ids: list[str], timeout: int):
    deadline = time.time() + timeout
    pending = set(source_ids)

    while pending and time.time() < deadline:
        rc, out, _ = run(["notebooklm", "source", "list", "--notebook", notebook_id, "--json"])
        if rc != 0:
            time.sleep(5)
            continue

        try:
            data = json.loads(out)
            sources = data.get("sources", [])
        except json.JSONDecodeError:
            time.sleep(5)
            continue

        for s in sources:
            sid = s.get("id", "")
            status = s.get("status", "").lower()
            if sid in pending and status in ("ready", "error"):
                symbol = "✓" if status == "ready" else "✗"
                print(f"  {symbol} {sid[:8]}... → {status}")
                pending.discard(sid)

        if pending:
            time.sleep(8)

    if pending:
        print(f"Timeout: {len(pending)} fonti ancora in elaborazione.", file=sys.stderr)
    else:
        print("Tutte le fonti sono pronte.")


def cmd_wait_sources(args):
    print(f"Controllo fonti del notebook {args.notebook[:8]}...")
    rc, out, _ = run(["notebooklm", "source", "list", "--notebook", args.notebook, "--json"])
    if rc != 0:
        sys.exit("Impossibile recuperare la lista delle fonti.")

    try:
        data = json.loads(out)
        source_ids = [s["id"] for s in data.get("sources", [])]
    except (json.JSONDecodeError, KeyError):
        sys.exit("Risposta non valida dalla CLI.")

    if not source_ids:
        print("Nessuna fonte trovata nel notebook.")
        return

    print(f"Attendo {len(source_ids)} fonti (timeout: {args.timeout}s)...")
    _wait_sources(args.notebook, source_ids, args.timeout)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Helper avanzato per gestione NotebookLM"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # map
    p_map = sub.add_parser("map", help="Salva mapping ID → nome")
    p_map.add_argument("--id", required=True, help="Notebook ID completo")
    p_map.add_argument("--name", required=True, help="Nome descrittivo")

    # list-map
    sub.add_parser("list-map", help="Mostra notebook mappati")

    # load-sources
    p_load = sub.add_parser("load-sources", help="Carica fonti da file")
    p_load.add_argument("--notebook", required=True, help="Notebook ID")
    p_load.add_argument("--file", required=True, help="File con un URL/path per riga")
    p_load.add_argument("--wait", action="store_true", help="Attendi elaborazione fonti")
    p_load.add_argument("--timeout", type=int, default=600, help="Timeout attesa (sec)")

    # wait-sources
    p_wait = sub.add_parser("wait-sources", help="Attendi elaborazione tutte le fonti")
    p_wait.add_argument("--notebook", required=True, help="Notebook ID")
    p_wait.add_argument("--timeout", type=int, default=600, help="Timeout (sec)")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "map": cmd_map,
        "list-map": cmd_list_map,
        "load-sources": cmd_load_sources,
        "wait-sources": cmd_wait_sources,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
