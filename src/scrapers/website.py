"""Website content scraper for lead enrichment."""

import asyncio
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from src.utils.logger import get_logger
from src.utils.rate_limit import RateLimiter

logger = get_logger("website")


class WebsiteScraper:
    """Scraper for extracting content from business websites."""

    # Common pages to check for contact info
    CONTACT_PATHS = [
        "/contact",
        "/contact-us",
        "/contactus",
        "/about",
        "/about-us",
        "/aboutus",
        "/team",
        "/our-team",
        "/people",
        "/company",
    ]

    def __init__(self, timeout: float = 10.0, requests_per_minute: int = 20):
        """Initialize the website scraper.

        Args:
            timeout: Request timeout in seconds.
            requests_per_minute: Rate limit for requests.
        """
        self.timeout = timeout
        self.rate_limiter = RateLimiter(requests_per_minute)
        self.client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )

    async def close(self) -> None:
        """Close the HTTP client."""
        await self.client.aclose()

    async def scrape_website(self, url: str) -> dict:
        """Scrape a website and its key pages.

        Args:
            url: Website URL to scrape.

        Returns:
            Dictionary with page content:
            {
                "homepage": {"html": str, "text": str, "soup": BeautifulSoup},
                "contact": {...},
                "about": {...},
                ...
            }
        """
        result = {
            "homepage": None,
            "contact_pages": [],
            "all_text": "",
            "reachable": False,
        }

        await self.rate_limiter.acquire()

        try:
            # Fetch homepage
            homepage_data = await self._fetch_page(url)
            if homepage_data:
                result["homepage"] = homepage_data
                result["reachable"] = True
                result["all_text"] = homepage_data.get("text", "")

                # Find and fetch contact/about pages
                contact_pages = await self._fetch_contact_pages(url, homepage_data)
                result["contact_pages"] = contact_pages

                # Combine all text
                for page_data in contact_pages:
                    result["all_text"] += "\n" + page_data.get("text", "")

        except Exception as e:
            logger.warning("website_scrape_failed", url=url, error=str(e))

        return result

    async def _fetch_page(self, url: str) -> dict | None:
        """Fetch a single page and parse it.

        Args:
            url: Page URL.

        Returns:
            Dictionary with html, text, and soup, or None if failed.
        """
        try:
            response = await self.client.get(url)
            response.raise_for_status()

            html = response.text
            soup = BeautifulSoup(html, "lxml")

            # Extract text content
            # Remove script and style elements
            for element in soup(["script", "style", "nav", "footer", "header"]):
                element.decompose()

            text = soup.get_text(separator=" ", strip=True)

            return {
                "url": str(response.url),
                "html": html,
                "text": text,
                "soup": soup,
            }

        except httpx.HTTPStatusError as e:
            logger.debug("page_http_error", url=url, status=e.response.status_code)
        except httpx.RequestError as e:
            logger.debug("page_request_error", url=url, error=str(e))
        except Exception as e:
            logger.debug("page_parse_error", url=url, error=str(e))

        return None

    async def _fetch_contact_pages(self, base_url: str, homepage_data: dict) -> list[dict]:
        """Find and fetch contact-related pages.

        Args:
            base_url: Website base URL.
            homepage_data: Parsed homepage data.

        Returns:
            List of parsed page data dictionaries.
        """
        pages_to_fetch = set()

        # Add common paths
        parsed = urlparse(base_url)
        base = f"{parsed.scheme}://{parsed.netloc}"

        for path in self.CONTACT_PATHS:
            pages_to_fetch.add(urljoin(base, path))

        # Look for contact links in homepage
        soup = homepage_data.get("soup")
        if soup:
            for link in soup.find_all("a", href=True):
                href = link.get("href", "").lower()
                link_text = link.get_text(strip=True).lower()

                if any(
                    keyword in href or keyword in link_text
                    for keyword in ["contact", "about", "team", "people"]
                ):
                    full_url = urljoin(base_url, link["href"])
                    # Only include same-domain links
                    if urlparse(full_url).netloc == parsed.netloc:
                        pages_to_fetch.add(full_url)

        # Limit number of pages to fetch
        pages_to_fetch = list(pages_to_fetch)[:5]

        # Fetch pages concurrently with rate limiting
        results = []
        for page_url in pages_to_fetch:
            await self.rate_limiter.acquire()
            page_data = await self._fetch_page(page_url)
            if page_data:
                results.append(page_data)

        return results
