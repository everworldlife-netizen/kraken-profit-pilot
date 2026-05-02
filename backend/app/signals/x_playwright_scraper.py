"""Playwright-based X tweet scraper for the active trading watchlist.

The market scanner can watch hundreds of Kraken pairs, but the X feed should
follow what the bot is actually trading or seriously considering. This module
scrapes a small dynamic watchlist: current live positions plus top candidates.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

POLL_INTERVAL = 300
STALE_GUARD = 540
FIAT_BASES = {"USD", "EUR", "GBP", "AUD", "CAD", "CHF", "JPY", "BRL"}

PAIR_QUERIES: dict[str, str] = {
    "BTC/USD": "$BTC Bitcoin",
    "ETH/USD": "$ETH Ethereum",
    "SOL/USD": "$SOL Solana",
}

_tweet_buffer: dict[str, dict[str, Any]] | None = None


def attach_buffer(buf: dict[str, dict[str, Any]]) -> None:
    """Called from main.py so this module writes directly into the live buffer."""
    global _tweet_buffer
    _tweet_buffer = buf


def query_for_pair(pair: str) -> str:
    base = pair.split("/", 1)[0].upper()
    if pair in PAIR_QUERIES:
        return PAIR_QUERIES[pair]
    if base in FIAT_BASES:
        return f"{base} USD forex"
    if len(base) <= 5:
        return f"${base} {base} crypto"
    return f"{base} crypto"


def _build_cookie_list(cookies_path: str) -> list[dict]:
    """Convert x_cookies.json to Playwright cookie format."""
    path = Path(cookies_path)
    if not path.exists():
        logger.warning("x_cookies.json not found at %s - scraper will run without auth", path)
        return []

    raw: dict[str, str] = json.loads(path.read_text())
    result = []
    for name, value in raw.items():
        result.append({
            "name": name,
            "value": str(value),
            "domain": ".x.com",
            "path": "/",
            "httpOnly": name in ("auth_token",),
            "secure": True,
            "sameSite": "None",
        })
    return result


async def _scrape_pair(page: Any, pair: str, query: str) -> list[str]:
    encoded = query.replace(" ", "+").replace("$", "%24")
    url = f"https://x.com/search?q={encoded}&src=typed_query&f=live"

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=20_000)
        await page.wait_for_selector('[data-testid="tweetText"]', timeout=8_000)
    except Exception as exc:
        logger.warning("Playwright: timeout/error loading %s search - %s", pair, exc)
        return []

    handles = await page.query_selector_all('[data-testid="tweetText"]')
    texts: list[str] = []
    for handle in handles:
        try:
            text = (await handle.inner_text()).strip()
            if text and len(text) > 15:
                texts.append(text)
        except Exception:
            pass

    return list(dict.fromkeys(texts))


async def _resolve_pairs(pairs_or_source: list[str] | Callable[[], list[str]]) -> list[str]:
    if callable(pairs_or_source):
        value = pairs_or_source()
        if inspect.isawaitable(value):
            value = await value
        return list(dict.fromkeys(value))
    return list(dict.fromkeys(pairs_or_source))


async def scrape_cycle(cookies_file: str, pairs_or_source: list[str] | Callable[[], list[str]]) -> None:
    if _tweet_buffer is None:
        logger.error("Playwright: buffer not attached - call attach_buffer() first")
        return

    from playwright.async_api import async_playwright

    pairs = await _resolve_pairs(pairs_or_source)
    logger.info("Playwright: starting scrape cycle for %d watched pair(s): %s", len(pairs), ", ".join(pairs))
    if not pairs:
        return

    cookies = _build_cookie_list(cookies_file)

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/136.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
            )
            if cookies:
                await context.add_cookies(cookies)

            page = await context.new_page()

            for pair in pairs:
                existing = _tweet_buffer.get(pair)
                if existing and time.time() - existing["ts"] < STALE_GUARD:
                    logger.debug("Playwright: %s buffer still fresh, skipping", pair)
                    continue

                tweets = await _scrape_pair(page, pair, query_for_pair(pair))
                if tweets:
                    _tweet_buffer[pair] = {"tweets": tweets, "ts": time.time()}
                    logger.info("Playwright: %s - scraped %d tweets and wrote to buffer", pair, len(tweets))
                else:
                    logger.warning("Playwright: %s - 0 tweets scraped", pair)

                await asyncio.sleep(2)

            await browser.close()

    except ImportError:
        logger.error("Playwright not installed - run: pip install playwright && playwright install chromium")
    except Exception as exc:
        logger.error("Playwright: scrape cycle failed - %s", exc, exc_info=True)


async def scraper_loop(cookies_file: str, pairs_or_source: list[str] | Callable[[], list[str]]) -> None:
    logger.info("Playwright scraper started - interval=%ds", POLL_INTERVAL)
    await scrape_cycle(cookies_file, pairs_or_source)
    await asyncio.sleep(30)
    await scrape_cycle(cookies_file, pairs_or_source)

    while True:
        await asyncio.sleep(POLL_INTERVAL)
        await scrape_cycle(cookies_file, pairs_or_source)
