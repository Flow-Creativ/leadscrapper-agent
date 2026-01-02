"""Google Maps business scraper."""

import asyncio
import re
from datetime import datetime
from urllib.parse import quote_plus

from playwright.async_api import Page, TimeoutError as PlaywrightTimeout

from config.settings import settings
from src.models.lead import RawLead
from src.utils.browser import (
    create_stealth_browser,
    human_like_delay,
    human_like_scroll,
    get_text_content,
)
from src.utils.logger import get_logger
from src.utils.rate_limit import RateLimiter

logger = get_logger("google_maps")


class GoogleMapsScraper:
    """Scraper for extracting business data from Google Maps."""

    MAPS_URL = "https://www.google.com/maps/search/{query}"

    def __init__(self, max_results: int | None = None):
        """Initialize the scraper.

        Args:
            max_results: Maximum number of results to scrape. Defaults to settings value.
        """
        self.max_results = max_results or settings.max_results_per_query
        self.rate_limiter = RateLimiter(settings.requests_per_minute)

    async def scrape(self, query: str) -> list[RawLead]:
        """Scrape Google Maps for businesses matching the query.

        Args:
            query: Search query (e.g., "coffee shops in Tokyo").

        Returns:
            List of RawLead objects.
        """
        logger.info("starting_scrape", query=query, max_results=self.max_results)

        async with create_stealth_browser() as (browser, context, page):
            # Navigate to Google Maps
            url = self.MAPS_URL.format(query=quote_plus(query))

            # Use "load" instead of "networkidle" - Google Maps has continuous requests
            await page.goto(url, wait_until="load", timeout=60000)
            await human_like_delay(2.0, 4.0)

            # Wait for results to load
            await self._wait_for_results(page)

            # Scroll to load more results
            await self._scroll_results(page)

            # Extract business listings
            leads = await self._extract_listings(page, query)

            logger.info("scrape_complete", query=query, leads_found=len(leads))
            return leads

    async def _wait_for_results(self, page: Page) -> None:
        """Wait for search results to appear."""
        # Try multiple selectors - Google Maps DOM structure can vary
        selectors = [
            'div[role="feed"]',
            'div[role="article"]',
            'a[href*="/maps/place/"]',
            '.Nv2PK',  # Common class for place cards
        ]

        for selector in selectors:
            try:
                await page.wait_for_selector(selector, timeout=15000)
                logger.debug("results_found", selector=selector)
                return
            except PlaywrightTimeout:
                continue

        # Last resort: wait a bit and hope content loaded
        logger.warning("no_standard_results_selector_found")
        await human_like_delay(3.0, 5.0)

    async def _scroll_results(self, page: Page) -> None:
        """Scroll through results to load more listings."""
        # Try to find the scrollable container
        results_container = await page.query_selector('div[role="feed"]')
        if not results_container:
            # Try alternative container
            results_container = await page.query_selector('div[role="main"]')
            if not results_container:
                logger.warning("no_results_container_using_page_scroll")
                # Fallback to page scroll
                for _ in range(5):
                    await page.keyboard.press("End")
                    await human_like_delay(1.5, 2.5)
                return

        previous_count = 0
        scroll_attempts = 0
        max_scroll_attempts = 30  # Increased from 20 for sparse results
        stale_count = 0
        max_stale_attempts = 5  # Increased from 3 for slower loading pages

        while scroll_attempts < max_scroll_attempts:
            # Get current listing count - try multiple selectors
            listings = await page.query_selector_all('div[role="article"]')
            if not listings:
                listings = await page.query_selector_all('a[href*="/maps/place/"]')

            current_count = len(listings)

            logger.debug("scroll_progress", listings=current_count)

            # Check if we have enough results
            if current_count >= self.max_results:
                logger.info("max_results_reached", count=current_count)
                break

            # Check if no new results loaded
            if current_count == previous_count:
                stale_count += 1
                if stale_count >= max_stale_attempts:
                    logger.info("no_more_results", count=current_count)
                    break
            else:
                stale_count = 0

            previous_count = current_count
            scroll_attempts += 1

            # Scroll the results container
            await page.evaluate(
                """
                const feed = document.querySelector('div[role="feed"]');
                if (feed) {
                    feed.scrollTop = feed.scrollHeight;
                } else {
                    window.scrollTo(0, document.body.scrollHeight);
                }
                """
            )

            await human_like_delay(1.5, 3.0)

    async def _extract_listings(self, page: Page, query: str) -> list[RawLead]:
        """Extract business data from visible listings."""
        leads = []
        seen_identifiers: set[str] = set()  # For deduplication

        # Try multiple selectors for listings
        listings = await page.query_selector_all('div[role="article"]')
        if not listings:
            listings = await page.query_selector_all('a[href*="/maps/place/"]')
        if not listings:
            listings = await page.query_selector_all('.Nv2PK')

        logger.info("extracting_listings", total=len(listings), limit=self.max_results)

        if not listings:
            logger.warning("no_listings_found")
            return leads

        for i, listing in enumerate(listings):
            # Stop if we have enough unique leads
            if len(leads) >= self.max_results:
                break

            await self.rate_limiter.acquire()

            try:
                lead = await self._extract_single_listing(page, listing, query, i)
                if lead:
                    # Deduplicate by place_id or name+address
                    identifier = lead.place_id or f"{lead.name}|{lead.address}"
                    if identifier not in seen_identifiers:
                        seen_identifiers.add(identifier)
                        leads.append(lead)
                        logger.debug("lead_extracted", name=lead.name, index=i)
                    else:
                        logger.debug("duplicate_skipped", name=lead.name, index=i)
            except Exception as e:
                logger.warning("listing_extraction_failed", index=i, error=str(e))
                continue

        return leads

    async def _extract_single_listing(
        self,
        page: Page,
        listing,
        query: str,
        index: int,
    ) -> RawLead | None:
        """Extract data from a single business listing."""
        try:
            # Click on the listing to open details panel
            await listing.click()
            await human_like_delay(1.0, 2.0)

            # Wait for details panel to load
            await page.wait_for_selector(
                'div[role="main"]',
                timeout=5000,
            )

            # Extract business name
            name = await self._extract_name(page)
            if not name:
                return None

            # Extract other fields
            phone = await self._extract_phone(page)
            website = await self._extract_website(page)
            address = await self._extract_address(page)
            category = await self._extract_category(page)
            rating, review_count = await self._extract_rating(page)
            place_id = await self._extract_place_id(page)
            maps_url = page.url

            # Create RawLead
            lead = RawLead(
                place_id=place_id or f"unknown_{index}",
                name=name,
                phone=phone,
                website=website,
                address=address or "Unknown",
                category=category or "Unknown",
                rating=rating,
                review_count=review_count,
                search_query=query,
                maps_url=maps_url,
                scraped_at=datetime.utcnow(),
            )

            return lead

        except Exception as e:
            logger.warning("extraction_error", index=index, error=str(e))
            return None

    async def _extract_name(self, page: Page) -> str | None:
        """Extract business name."""
        selectors = [
            'h1.DUwDvf',
            'h1[data-attrid="title"]',
            'div[role="main"] h1',
        ]
        for selector in selectors:
            name = await get_text_content(page, selector)
            if name:
                return name.strip()
        return None

    async def _extract_phone(self, page: Page) -> str | None:
        """Extract phone number."""
        try:
            # Look for phone button/link (most reliable)
            phone_button = await page.query_selector(
                'button[data-item-id^="phone:"]'
            )
            if phone_button:
                aria_label = await phone_button.get_attribute("aria-label")
                if aria_label:
                    # Remove various phone prefixes (English and Indonesian)
                    phone_text = re.sub(
                        r'^(?:Phone|Telepon|Tel|Telp):?\s*',
                        '',
                        aria_label,
                        flags=re.IGNORECASE
                    )
                    if phone_text and len(phone_text) >= 8:
                        return phone_text.strip()

            # Alternative: look for tel: links
            tel_link = await page.query_selector('a[href^="tel:"]')
            if tel_link:
                href = await tel_link.get_attribute("href")
                if href:
                    phone = href.replace("tel:", "").strip()
                    if len(phone) >= 8:
                        return phone

        except Exception as e:
            logger.debug("phone_extraction_failed", error=str(e))

        return None

    async def _extract_website(self, page: Page) -> str | None:
        """Extract website URL."""
        try:
            # Look for website button
            website_button = await page.query_selector(
                'a[data-item-id="authority"]'
            )
            if website_button:
                href = await website_button.get_attribute("href")
                if href:
                    return href

            # Alternative selector
            website_link = await page.query_selector(
                'a[aria-label*="Website"]'
            )
            if website_link:
                href = await website_link.get_attribute("href")
                if href:
                    return href

        except Exception as e:
            logger.debug("website_extraction_failed", error=str(e))

        return None

    async def _extract_address(self, page: Page) -> str | None:
        """Extract business address."""
        try:
            # Look for address button
            address_button = await page.query_selector(
                'button[data-item-id="address"]'
            )
            if address_button:
                aria_label = await address_button.get_attribute("aria-label")
                if aria_label:
                    # Remove various address prefixes (English and Indonesian)
                    address = re.sub(
                        r'^(?:Address|Alamat):?\s*',
                        '',
                        aria_label,
                        flags=re.IGNORECASE
                    )
                    return address.strip()

            # Alternative: look for address in aria-labels
            buttons = await page.query_selector_all('button[aria-label]')
            for button in buttons:
                label = await button.get_attribute("aria-label")
                if label and any(
                    indicator in label.lower()
                    for indicator in ["street", "road", "ave", "blvd", "drive", "jl.", "jalan"]
                ):
                    # Clean prefix if present
                    address = re.sub(
                        r'^(?:Address|Alamat):?\s*',
                        '',
                        label,
                        flags=re.IGNORECASE
                    )
                    return address.strip()

        except Exception as e:
            logger.debug("address_extraction_failed", error=str(e))

        return None

    async def _extract_category(self, page: Page) -> str | None:
        """Extract business category."""
        try:
            # Method 1: Category is usually in a button with specific styling
            category_button = await page.query_selector(
                'button.DkEaL'
            )
            if category_button:
                text = await category_button.inner_text()
                if text:
                    return text.strip()

            # Method 2: Look in the details area with span
            category_span = await page.query_selector(
                'span.DkEaL'
            )
            if category_span:
                text = await category_span.inner_text()
                if text:
                    return text.strip()

            # Method 3: Look for category in aria-label with "Category" keyword
            category_elements = await page.query_selector_all('[aria-label*="Category"]')
            for elem in category_elements:
                label = await elem.get_attribute("aria-label")
                if label:
                    # Extract category from "Category: Restaurant" format
                    match = re.search(r'Category:?\s*(.+)', label, re.IGNORECASE)
                    if match:
                        return match.group(1).strip()

            # Method 4: Look for jsaction category button (common in Maps)
            jsaction_buttons = await page.query_selector_all('button[jsaction*="category"]')
            for btn in jsaction_buttons:
                text = await btn.inner_text()
                if text and len(text) < 50:  # Reasonable category length
                    return text.strip()

            # Method 5: Look for first clickable category-like element after title
            category_candidates = await page.query_selector_all('button.fontBodyMedium')
            for candidate in category_candidates[:3]:  # Check first 3 only
                text = await candidate.inner_text()
                if text and len(text) < 40 and not any(char.isdigit() for char in text[:5]):
                    return text.strip()

        except Exception as e:
            logger.debug("category_extraction_failed", error=str(e))

        return None

    async def _extract_rating(self, page: Page) -> tuple[float | None, int]:
        """Extract rating and review count."""
        rating = None
        review_count = 0

        try:
            # Method 1: Look for rating in aria-label with "stars" or "bintang"
            rating_selectors = [
                'div[role="img"][aria-label*="stars"]',
                'div[role="img"][aria-label*="bintang"]',  # Indonesian
                'span[role="img"][aria-label*="stars"]',
                'span[role="img"][aria-label*="bintang"]',
            ]
            for selector in rating_selectors:
                rating_element = await page.query_selector(selector)
                if rating_element:
                    aria_label = await rating_element.get_attribute("aria-label")
                    if aria_label:
                        # Match "4.5 stars" or "4,5 bintang" (Indonesian uses comma)
                        match = re.search(r'([\d.,]+)\s*(?:stars?|bintang)', aria_label, re.IGNORECASE)
                        if match:
                            rating_str = match.group(1).replace(',', '.')
                            rating = float(rating_str)
                            break

            # Method 2: Look for rating span near star icon (common pattern)
            if rating is None:
                # Find the rating display area
                rating_containers = await page.query_selector_all('.F7nice')
                for container in rating_containers:
                    text = await container.inner_text()
                    if text:
                        # Match patterns like "4.5" or "4,5"
                        match = re.match(r'^([\d.,]+)$', text.strip())
                        if match:
                            rating_str = match.group(1).replace(',', '.')
                            val = float(rating_str)
                            if 0 <= val <= 5:
                                rating = val
                                break

            # Method 3: Look for rating in specific span with aria-hidden
            if rating is None:
                rating_spans = await page.query_selector_all('span.ceNzKf, span.ZkP5Je')
                for span in rating_spans:
                    aria_label = await span.get_attribute("aria-label")
                    if aria_label:
                        match = re.search(r'([\d.,]+)\s*(?:out of|dari|stars?|bintang)', aria_label, re.IGNORECASE)
                        if match:
                            rating_str = match.group(1).replace(',', '.')
                            rating = float(rating_str)
                            break

            # Method 4: Parse page content for rating patterns
            if rating is None:
                content = await page.content()
                # Look for various rating patterns
                patterns = [
                    r'aria-label="([\d.,]+)\s*(?:stars?|bintang)"',
                    r'"rating":\s*([\d.]+)',  # JSON data
                    r'>([\d.,]+)</span>\s*<span[^>]*>(?:stars?|bintang|⭐)',
                ]
                for pattern in patterns:
                    match = re.search(pattern, content, re.IGNORECASE)
                    if match:
                        rating_str = match.group(1).replace(',', '.')
                        val = float(rating_str)
                        if 0 <= val <= 5:
                            rating = val
                            break

            # Look for review count
            content = await page.content()
            # Match patterns like "(1,234 reviews)" or "1.234 ulasan"
            review_patterns = [
                r'\(?([\d.,]+)\s*reviews?\)?',
                r'\(?([\d.,]+)\s*ulasan\)?',  # Indonesian
                r'Reviews?\s*\(?([\d.,]+)\)?',
                r'"userRatingCount":\s*([\d]+)',  # JSON data
            ]
            for pattern in review_patterns:
                match = re.search(pattern, content, re.IGNORECASE)
                if match:
                    count_str = match.group(1).replace(',', '').replace('.', '')
                    review_count = int(count_str)
                    break

        except Exception as e:
            logger.debug("rating_extraction_failed", error=str(e))

        return rating, review_count

    async def _extract_place_id(self, page: Page) -> str | None:
        """Extract Google Place ID from URL or page data."""
        try:
            url = page.url
            # Place ID is in URL after /place/
            match = re.search(r'/place/([^/]+)', url)
            if match:
                return match.group(1)

            # Alternative: look in data attributes
            match = re.search(r'0x[\da-f]+:0x[\da-f]+', url)
            if match:
                return match.group()

        except Exception as e:
            logger.debug("place_id_extraction_failed", error=str(e))

        return None
