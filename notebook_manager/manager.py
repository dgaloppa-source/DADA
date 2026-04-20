"""
NotebookLM manager: create notebooks, load sources, generate outputs.
Requires: notebooklm login (run once in terminal to authenticate).
"""

import asyncio
import json
import os
from pathlib import Path

from notebooklm import NotebookLMClient

NOTEBOOKS_MAP = Path(__file__).parent / "notebooks.json"


def _load_map() -> dict:
    if NOTEBOOKS_MAP.exists():
        return json.loads(NOTEBOOKS_MAP.read_text())
    return {"notebooks": {}}


def _save_map(data: dict) -> None:
    NOTEBOOKS_MAP.write_text(json.dumps(data, indent=2))


def _storage_path() -> str:
    """Return Playwright storage path used by `notebooklm login`."""
    xdg = os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
    return str(Path(xdg) / "notebooklm-py" / "storage.json")


# ---------------------------------------------------------------------------
# Notebook management
# ---------------------------------------------------------------------------

async def create_notebook(alias: str, title: str) -> dict:
    """Create a new notebook and register it under `alias` in notebooks.json."""
    async with (await NotebookLMClient.from_storage(_storage_path())) as client:
        nb = await client.notebooks.create(title)
        data = _load_map()
        data["notebooks"][alias] = {"id": nb.id, "title": title}
        _save_map(data)
        return {"alias": alias, "id": nb.id, "title": title}


async def list_notebooks() -> list[dict]:
    """List all notebooks from NotebookLM and refresh the local map."""
    async with (await NotebookLMClient.from_storage(_storage_path())) as client:
        notebooks = await client.notebooks.list()
        data = _load_map()
        # Update map with any notebooks that already have an alias
        reverse = {v["id"]: k for k, v in data["notebooks"].items()}
        result = []
        for nb in notebooks:
            alias = reverse.get(nb.id, nb.id[:8])
            result.append({"alias": alias, "id": nb.id, "title": nb.title})
        return result


def get_notebook_id(alias_or_id: str) -> str:
    """Resolve alias -> real notebook ID (falls through if already an ID)."""
    data = _load_map()
    entry = data["notebooks"].get(alias_or_id)
    return entry["id"] if entry else alias_or_id


# ---------------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------------

async def add_source(alias_or_id: str, source_type: str, value: str) -> dict:
    """
    Add a source to a notebook.
    source_type: 'web' | 'youtube' | 'pdf' | 'text'
    value: URL for web/youtube, local path for pdf, raw string for text.
    """
    notebook_id = get_notebook_id(alias_or_id)
    async with (await NotebookLMClient.from_storage(_storage_path())) as client:
        match source_type:
            case "web":
                src = await client.sources.add_web(notebook_id, value)
            case "youtube":
                src = await client.sources.add_youtube(notebook_id, value)
            case "pdf":
                with open(value, "rb") as f:
                    src = await client.sources.add_pdf(notebook_id, f)
            case "text":
                src = await client.sources.add_text(notebook_id, value)
            case _:
                raise ValueError(f"Unknown source_type: {source_type}. Use web/youtube/pdf/text.")
        return {"source_id": src.id, "type": source_type, "notebook_id": notebook_id}


async def add_sources_bulk(alias_or_id: str, sources: list[dict]) -> list[dict]:
    """
    Add multiple sources at once.
    sources: [{"type": "web"|"youtube"|"pdf"|"text", "value": "..."}]
    """
    results = []
    for s in sources:
        result = await add_source(alias_or_id, s["type"], s["value"])
        results.append(result)
    return results


# ---------------------------------------------------------------------------
# Output generation
# ---------------------------------------------------------------------------

async def generate_output(alias_or_id: str, output_type: str, **kwargs) -> dict:
    """
    Generate content from a notebook.
    output_type: 'flashcards' | 'slides' | 'infographic' | 'audio' | 'quiz'
    """
    notebook_id = get_notebook_id(alias_or_id)
    async with (await NotebookLMClient.from_storage(_storage_path())) as client:
        match output_type:
            case "flashcards":
                artifact = await client.artifacts.generate_flashcards(notebook_id)
            case "slides":
                from notebooklm import SlideDeckFormat
                fmt = kwargs.get("format", SlideDeckFormat.MARKDOWN)
                artifact = await client.artifacts.generate_slide_deck(notebook_id, fmt)
            case "infographic":
                from notebooklm import InfographicOrientation
                orientation = kwargs.get("orientation", InfographicOrientation.PORTRAIT)
                artifact = await client.artifacts.generate_infographic(notebook_id, orientation)
            case "audio":
                artifact = await client.artifacts.generate_audio(notebook_id)
            case "quiz":
                from notebooklm import QuizDifficulty
                difficulty = kwargs.get("difficulty", QuizDifficulty.MEDIUM)
                artifact = await client.artifacts.generate_quiz(notebook_id, difficulty)
            case _:
                raise ValueError(f"Unknown output_type: {output_type}. Use flashcards/slides/infographic/audio/quiz.")
        return {"artifact_id": artifact.id, "type": output_type, "notebook_id": notebook_id}


async def download_artifact(artifact_id: str, output_path: str) -> str:
    """Download a generated artifact to a local file."""
    async with (await NotebookLMClient.from_storage(_storage_path())) as client:
        await client.artifacts.download(artifact_id, output_path)
    return output_path


# ---------------------------------------------------------------------------
# Connection check
# ---------------------------------------------------------------------------

async def check_connection() -> dict:
    """Verify authentication and return notebook count."""
    try:
        notebooks = await list_notebooks()
        return {"status": "ok", "notebook_count": len(notebooks), "notebooks": notebooks}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ---------------------------------------------------------------------------
# CLI entry points (synchronous wrappers)
# ---------------------------------------------------------------------------

def run_create(alias: str, title: str):
    return asyncio.run(create_notebook(alias, title))

def run_list():
    return asyncio.run(list_notebooks())

def run_add_source(alias_or_id: str, source_type: str, value: str):
    return asyncio.run(add_source(alias_or_id, source_type, value))

def run_generate(alias_or_id: str, output_type: str, **kwargs):
    return asyncio.run(generate_output(alias_or_id, output_type, **kwargs))

def run_check():
    return asyncio.run(check_connection())
