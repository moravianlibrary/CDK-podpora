import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np

import settings
from app.statuses import UNKNOWN, VYPADEK, status_from_seconds

CHROMIUM_ARGS = [
    "--headless=new",
    f"--window-size={settings.VIEWPORT_WIDTH},{settings.VIEWPORT_HEIGHT}",
    "--force-device-scale-factor=1",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--log-level=3",
    "--disable-extensions",
    "--disable-infobars",
    "--disable-blink-features=AutomationControlled",
    "--disable-background-networking",
    "--disable-background-timer-throttling",
    "--disable-client-side-phishing-detection",
    "--disable-default-apps",
    "--disable-popup-blocking",
    "--disable-prompt-on-repost",
    "--disable-sync",
    "--metrics-recording-only",
    "--mute-audio",
]
VIEWPORT = {"width": settings.VIEWPORT_WIDTH, "height": settings.VIEWPORT_HEIGHT}

OUTCOME_OK = "ok"
OUTCOME_NAV_TIMEOUT = "nav_timeout"
OUTCOME_ROI_TIMEOUT = "roi_timeout"
OUTCOME_BASELINE_ERROR = "baseline_error"
OUTCOME_BASELINE_INVALID = "baseline_invalid"


@dataclass
class VisualMeasurement:
    t1: Optional[float]
    t2: Optional[float]
    status: str
    outcome: str
    baseline_path: Optional[str] = None
    error: Optional[str] = None
    test_matched: bool = False
    main_matched: bool = False
    matched_on_first_poll: bool = False
    nav_seconds: Optional[float] = None


def _default_user_agent(browser) -> str:
    probe = browser.new_context()
    try:
        return probe.new_page().evaluate("navigator.userAgent")
    finally:
        probe.close()


def launch_browser(playwright):
    browser = playwright.chromium.launch(headless=True, args=CHROMIUM_ARGS)
    context = browser.new_context(
        viewport=VIEWPORT,
        device_scale_factor=1,
        user_agent=f"{_default_user_agent(browser)} {settings.PROBE_USER_AGENT}",
    )
    page = context.new_page()
    page.set_default_timeout(30000)
    page.set_default_navigation_timeout(60000)
    return browser, context, page


def close_browser(playwright=None, browser=None, context=None, page=None):
    for closable in (page, context, browser):
        try:
            if closable is not None:
                closable.close()
        except Exception:
            pass
    try:
        if playwright is not None:
            playwright.stop()
    except Exception:
        pass


def clear_browser_data(page, context) -> None:
    try:
        context.clear_cookies()
        client = context.new_cdp_session(page)
        client.send("Network.clearBrowserCache")
        client.send("Network.clearBrowserCookies")
    except Exception:
        pass


def crop(image, roi: Tuple[int, int, int, int]):
    x, y, w, h = roi
    if image is None:
        return None
    height, width = image.shape[:2]
    if x < 0 or y < 0 or x + w > width or y + h > height:
        return None
    return image[y : y + h, x : x + w]


def is_region_similar(baseline_crop, current_crop, diff_threshold=15, similarity_ratio=0.95) -> bool:
    if baseline_crop is None or current_crop is None:
        return False
    if baseline_crop.shape != current_crop.shape:
        return False
    diff = cv2.absdiff(baseline_crop, current_crop)
    diff_gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(diff_gray, diff_threshold, 255, cv2.THRESH_BINARY)
    total = mask.shape[0] * mask.shape[1]
    if not total:
        return False
    return 1.0 - (cv2.countNonZero(mask) / total) >= similarity_ratio


def region_similarity(a, b, diff_threshold=15) -> float:
    if a is None or b is None or a.shape != b.shape:
        return 0.0
    diff = cv2.absdiff(a, b)
    diff_gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    _, mask = cv2.threshold(diff_gray, diff_threshold, 255, cv2.THRESH_BINARY)
    total = mask.shape[0] * mask.shape[1]
    if not total:
        return 0.0
    return round(1.0 - (cv2.countNonZero(mask) / total), 4)


def screenshot_image(page):
    png = page.screenshot()
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)


def capture_baseline(page, url: str, settle_sec: float = None):
    settle_sec = settings.BASELINE_SETTLE_SEC if settle_sec is None else settle_sec
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(int(settle_sec * 1000))
    return screenshot_image(page)


def measure_once(page, url: str, baseline_image, roi_test, roi_main, thresholds) -> VisualMeasurement:
    if baseline_image is None:
        return VisualMeasurement(None, None, UNKNOWN, OUTCOME_BASELINE_ERROR,
                                 error="baseline image unreadable")

    baseline_test = crop(baseline_image, roi_test)
    baseline_main = crop(baseline_image, roi_main)
    if baseline_test is None or baseline_main is None:
        return VisualMeasurement(None, None, UNKNOWN, OUTCOME_BASELINE_ERROR,
                                 error="ROI does not fit the baseline image")

    timeout = settings.VISUAL_TIMEOUT_SEC
    started = time.time()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=int(timeout * 2000))
        nav_seconds = round(time.time() - started, 2)
    except Exception as exc:
        elapsed = round(time.time() - started, 2)
        return VisualMeasurement(
            t1=elapsed,
            t2=timeout,
            status=VYPADEK,
            outcome=OUTCOME_NAV_TIMEOUT,
            error=f"{type(exc).__name__}: {exc}"[:200],
        )

    test_at = None
    main_at = None
    poll = 0
    test_poll = None
    main_poll = None
    while True:
        elapsed = time.time() - started
        if elapsed > timeout:
            break

        current = screenshot_image(page)
        if current is None or current.shape != baseline_image.shape:
            time.sleep(settings.VISUAL_POLL_SEC)
            continue

        if test_at is None and is_region_similar(baseline_test, crop(current, roi_test)):
            test_at = time.time()
            test_poll = poll
        if test_at is not None and main_at is None:
            if is_region_similar(baseline_main, crop(current, roi_main)):
                main_at = time.time()
                main_poll = poll
        if test_at is not None and main_at is not None:
            break
        poll += 1
        time.sleep(settings.VISUAL_POLL_SEC)

    outcome = OUTCOME_OK
    if test_at is None or main_at is None:
        outcome = OUTCOME_ROI_TIMEOUT

    t1 = round((test_at - started), 2) if test_at else timeout
    t2 = round((main_at - started), 2) if main_at else timeout
    status = status_from_seconds(t2, thresholds.visual_warn_sec, thresholds.visual_fail_sec)
    return VisualMeasurement(
        t1=t1,
        t2=t2,
        status=status,
        outcome=outcome,
        test_matched=test_at is not None,
        main_matched=main_at is not None,
        matched_on_first_poll=(test_poll == 0 and main_poll == 0),
        nav_seconds=nav_seconds,
    )
