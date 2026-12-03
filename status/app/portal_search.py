import re
import time
from dataclasses import dataclass

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError


@dataclass
class PortalSearchMeasurement:
    term: str
    home_seconds: float = 0.0
    search_seconds: float = 0.0
    home_error: str = ""
    search_error: str = ""
    results_text: str = ""
    thumbnail_width: int = 0


def measure_portal_search(page, home_url: str, term: str, timeout_sec: float) -> PortalSearchMeasurement:
    result = PortalSearchMeasurement(term=term)
    timeout_ms = int(timeout_sec * 1000)
    home_started = time.monotonic()
    try:
        page.goto(home_url, wait_until="domcontentloaded", timeout=timeout_ms)
        search_input = page.locator("input.mat-mdc-autocomplete-trigger").first
        search_input.wait_for(state="visible", timeout=timeout_ms)
        page.wait_for_function(
            """() => {
                const input = document.querySelector('input.mat-mdc-autocomplete-trigger');
                return input && !input.disabled && input.getAttribute('aria-disabled') !== 'true';
            }""",
            timeout=timeout_ms,
        )
        result.home_seconds = round(time.monotonic() - home_started, 3)
    except PlaywrightTimeoutError:
        result.home_seconds = round(time.monotonic() - home_started, 3)
        result.home_error = "home_search_input_timeout"
        result.search_error = "home_unavailable"
        return result
    except Exception as exc:
        result.home_seconds = round(time.monotonic() - home_started, 3)
        result.home_error = type(exc).__name__
        result.search_error = "home_unavailable"
        return result

    search_started = None
    try:
        search_input.fill(term)
        search_started = time.monotonic()
        search_input.press("Enter")
        page.wait_for_url("**/search**", timeout=timeout_ms)
        page.wait_for_function(
            """() => {
                const root = document.querySelector('app-search-results-page');
                const range = root && root.querySelector('span.results-range');
                if (!range || !range.textContent.trim()) return false;
                if (root.innerText.toLowerCase().includes('loading search results')) return false;
                const text = range.textContent.replace(/\\s/g, '');
                const count = text.match(/(\\d+)[-–](\\d+)\\/(\\d+)/);
                if (count && Number(count[3]) === 0) {
                    return root.querySelectorAll('app-record-item').length === 0 &&
                        root.querySelectorAll('.skeleton').length === 0;
                }
                const image = root.querySelector('div.record-item-card__image img');
                return image && image.complete && image.naturalWidth > 0;
            }""",
            timeout=timeout_ms,
        )
        result.search_seconds = round(time.monotonic() - search_started, 3)
        root = page.locator("app-search-results-page")
        result.results_text = root.locator("span.results-range").first.inner_text().strip()
        result.thumbnail_width = int(
            root.locator("div.record-item-card__image img").first.evaluate("image => image.naturalWidth")
            if root.locator("div.record-item-card__image img").count()
            else 0
        )
        if not re.search(r"\d+\s*[-–]\s*\d+\s*/\s*0\b", result.results_text) and result.thumbnail_width <= 0:
            result.search_error = "search_results_not_visible"
    except PlaywrightTimeoutError:
        search_started = search_started or time.monotonic()
        result.search_seconds = round(time.monotonic() - search_started, 3)
        result.search_error = "search_results_timeout"
    except Exception as exc:
        search_started = search_started or time.monotonic()
        result.search_seconds = round(time.monotonic() - search_started, 3)
        result.search_error = type(exc).__name__
    return result
