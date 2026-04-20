import asyncio
import os
from pathlib import Path

NOTEBOOKLM_URL = "https://notebooklm.google.com"

_storage_dir = Path(os.environ.get("NOTEBOOKLM_HOME", Path.home() / ".notebooklm"))
_storage_file = _storage_dir / "storage_state.json"
_browser_profile_dir = _storage_dir / "browser_profile"


async def _login_async() -> None:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        raise SystemExit(
            "Playwright is required for login. Install it with:\n"
            "  pip install playwright && playwright install chromium"
        )

    _storage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    _browser_profile_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    print("Opening browser — please complete Google sign-in.")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(_browser_profile_dir),
            headless=False,
            args=["--no-sandbox"],
        )

        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto(NOTEBOOKLM_URL)

        print("Waiting for login… (up to 5 minutes)")
        await page.wait_for_url(
            lambda url: "notebooklm.google.com" in url
            and "accounts.google.com" not in url,
            timeout=300_000,
        )

        await context.storage_state(path=str(_storage_file))
        _storage_file.chmod(0o600)
        await context.close()

    print(f"Login successful. Credentials saved to {_storage_file}")


def login() -> None:
    asyncio.run(_login_async())
