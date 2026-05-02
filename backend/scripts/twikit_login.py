"""
One-shot interactive cookie bootstrap for X / Twitter via twikit.

Run from the project root (kraken-profit-pilot/):

    python -m backend.scripts.twikit_login

What it does
------------
1. Reads X_USERNAME, X_EMAIL, X_PASSWORD, X_COOKIES_FILE from backend/.env
2. Logs in via twikit --- if X sends a confirmation code to your email,
   twikit will prompt you to paste it here (no extra code needed).
3. Saves cookies to X_COOKIES_FILE (default: x_cookies.json)
4. On the next poll cycle the running backend loads these cookies and
   x_provider_state flips to "LIVE" in /api/status.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path


def _load_settings():
    """Import app settings --- works when run as  python -m backend.scripts.twikit_login."""
    try:
        from app.config import get_settings
        return get_settings()
    except ImportError:
        # Fallback: parse .env manually if app package isn't on sys.path
        env_path = Path(__file__).resolve().parents[2] / "backend" / ".env"
        if not env_path.exists():
            env_path = Path(__file__).resolve().parents[1] / ".env"

        env: dict[str, str] = {}
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip().strip('"').strip("'")

        import os
        for key in ("X_USERNAME", "X_EMAIL", "X_PASSWORD", "X_COOKIES_FILE"):
            if key in os.environ:
                env[key] = os.environ[key]

        class _FakeSettings:
            x_username    = env.get("X_USERNAME", "")
            x_email       = env.get("X_EMAIL", "")
            x_password    = env.get("X_PASSWORD", "")
            x_cookies_file = env.get("X_COOKIES_FILE", "x_cookies.json")

        return _FakeSettings()


async def main() -> None:
    cfg = _load_settings()

    missing = [k for k, v in [
        ("X_USERNAME", cfg.x_username),
        ("X_EMAIL",    cfg.x_email),
        ("X_PASSWORD", cfg.x_password),
    ] if not v]

    if missing:
        print(f"[error] Missing env vars: {', '.join(missing)}")
        print("        Set them in backend/.env and retry.")
        sys.exit(1)

    cookies_path = Path(cfg.x_cookies_file)
    print(f"[info] Logging in as @{cfg.x_username} ({cfg.x_email})")
    print(f"[info] Cookies will be saved to: {cookies_path.resolve()}")

    try:
        from twikit import Client
    except ImportError:
        print("[error] twikit not installed.  Run:  pip install twikit")
        sys.exit(1)

    client = Client("en-US")

    try:
        await client.login(
            auth_info_1=cfg.x_username,
            auth_info_2=cfg.x_email,
            password=cfg.x_password,
        )
    except Exception:
        import traceback
        print("\n[error] Login failed:")
        traceback.print_exc()
        print(
            "\nCommon causes:\n"
            "  1. X sent an email verification code --- twikit should have prompted above.\n"
            "     If no prompt appeared, upgrade:  pip install --upgrade twikit\n"
            "  2. X_USERNAME must be your handle WITHOUT the @ sign.\n"
            "  3. Account may be rate-limited --- wait 15 min and retry.\n"
        )
        sys.exit(1)

    cookies_path.parent.mkdir(parents=True, exist_ok=True)
    client.save_cookies(str(cookies_path))

    print(f"\n[ok] Cookies saved to {cookies_path.resolve()}")
    print(
        "\nNext steps:\n"
        "  1. Restart the backend (or wait for the next poll cycle).\n"
        "  2. GET /api/status --- x_provider_state should now be 'LIVE'.\n"
        "  3. Once you confirm a live snapshot, re-enable live mode:\n"
        "       POST /api/control  {\"mode\": \"live\"}\n"
    )


if __name__ == "__main__":
    asyncio.run(main())
