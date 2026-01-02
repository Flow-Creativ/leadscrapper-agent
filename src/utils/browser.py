"""Browser utilities for stealth web scraping with Playwright."""

import asyncio
import random
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from playwright.async_api import Browser, BrowserContext, Page, async_playwright
from playwright_stealth import Stealth

from config.settings import settings
from src.utils.logger import get_logger

logger = get_logger("browser")


@asynccontextmanager
async def create_stealth_browser(
    headless: bool | None = None,
) -> AsyncGenerator[tuple[Browser, BrowserContext, Page], None]:
    """Create a stealth browser session with anti-detection measures.

    Args:
        headless: Whether to run headless. Defaults to settings value.

    Yields:
        Tuple of (browser, context, page).
    """
    if headless is None:
        headless = settings.headless

    playwright = await async_playwright().start()

    try:
        browser = await playwright.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-infobars",
                "--window-size=1920,1080",
            ],
        )

        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale=settings.browser_locale,
            timezone_id="America/New_York",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            java_script_enabled=True,
            ignore_https_errors=True,
        )

        page = await context.new_page()

        # Apply stealth mode
        stealth = Stealth()
        await stealth.apply_stealth_async(page)

        logger.info("browser_created", headless=headless)

        yield browser, context, page

    finally:
        await browser.close()
        await playwright.stop()
        logger.info("browser_closed")


async def human_like_delay(
    min_seconds: float | None = None,
    max_seconds: float | None = None,
) -> None:
    """Add a random delay to mimic human behavior.

    Args:
        min_seconds: Minimum delay. Defaults to settings value.
        max_seconds: Maximum delay. Defaults to settings value.
    """
    if min_seconds is None:
        min_seconds = settings.scroll_delay_min
    if max_seconds is None:
        max_seconds = settings.scroll_delay_max

    delay = random.uniform(min_seconds, max_seconds)
    await asyncio.sleep(delay)


async def human_like_scroll(page: Page, scroll_count: int = 3) -> None:
    """Scroll the page like a human would.

    Args:
        page: Playwright page to scroll.
        scroll_count: Number of scroll actions.
    """
    for _ in range(scroll_count):
        scroll_amount = random.randint(300, 700)
        await page.mouse.wheel(0, scroll_amount)
        await human_like_delay(0.5, 1.5)


async def human_like_type(page: Page, selector: str, text: str) -> None:
    """Type text with human-like delays between keystrokes.

    Args:
        page: Playwright page.
        selector: Element selector to type into.
        text: Text to type.
    """
    await page.click(selector)
    for char in text:
        await page.keyboard.type(char, delay=random.randint(50, 150))


async def safe_click(page: Page, selector: str, timeout: int = 5000) -> bool:
    """Safely click an element, returning False if not found.

    Args:
        page: Playwright page.
        selector: Element selector to click.
        timeout: Maximum wait time in milliseconds.

    Returns:
        True if clicked, False if element not found.
    """
    try:
        await page.wait_for_selector(selector, timeout=timeout)
        await page.click(selector)
        return True
    except Exception:
        return False


async def get_text_content(page: Page, selector: str) -> str | None:
    """Safely get text content from an element.

    Args:
        page: Playwright page.
        selector: Element selector.

    Returns:
        Text content or None if not found.
    """
    try:
        element = await page.query_selector(selector)
        if element:
            return await element.inner_text()
    except Exception:
        pass
    return None
