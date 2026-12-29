import json
import logging
import os
import re
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

PRODUCT_URL = "https://www.zara.com/ca/en/double-breasted-satin-blazer-dress-p04772229.html?v1=552240559"
PRODUCT_REFERENCE = "4772/229/251"
TARGET_COLOR = "Oyster White"
TARGET_SIZE = "L"
STATE_FILE = Path("state.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").casefold())


def inspect_zara():
    """Open the actual Zara product page and inspect size controls.

    Zara can change its page markup. This deliberately fails closed (unknown)
    rather than treating an unrecognized page as out of stock or in stock.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            locale="en-CA",
            viewport={"width": 1440, "height": 1000},
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        try:
            page.goto(PRODUCT_URL, wait_until="domcontentloaded", timeout=60000)
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except PlaywrightTimeoutError:
                pass
            page.wait_for_timeout(4000)

            # Select Oyster White if the product page exposes colour swatches.
            # Search visible controls by accessible label/title/text.
            color_controls = page.locator("button, [role='button'], a")
            for i in range(min(color_controls.count(), 250)):
                el = color_controls.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    label = " ".join([
                        el.inner_text(timeout=300).strip(),
                        el.get_attribute("aria-label") or "",
                        el.get_attribute("title") or "",
                    ])
                    if norm(TARGET_COLOR) in norm(label):
                        el.click(timeout=1500)
                        page.wait_for_timeout(1500)
                        break
                except Exception:
                    continue

            # Open size selector if it is collapsed.
            for selector in [
                "button:has-text('Select a size')",
                "button:has-text('Choose a size')",
                "[data-qa-action='size-selector']",
            ]:
                try:
                    loc = page.locator(selector).first
                    if loc.is_visible(timeout=500):
                        loc.click(timeout=1500)
                        page.wait_for_timeout(800)
                        break
                except Exception:
                    pass

            # Collect exact size-L controls, preferring buttons/options/list items.
            candidates = page.locator("button, [role='option'], li, [role='button']")
            found = []
            for i in range(min(candidates.count(), 500)):
                el = candidates.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    txt = (el.inner_text(timeout=300) or "").strip()
                    aria = el.get_attribute("aria-label") or ""
                    title = el.get_attribute("title") or ""
                    combined = " ".join([txt, aria, title]).strip()
                    # Avoid matching random letter L in page text.
                    exact_size = norm(txt) == norm(TARGET_SIZE)
                    labelled_size = (
                        re.search(r"(^|\b)size\s*L(\b|$)", combined, re.I)
                        or re.search(r"(^|\b)L\s*(size)?(\b|$)", combined, re.I)
                    )
                    if not (exact_size or labelled_size):
                        continue

                    disabled = (
                        el.is_disabled()
                        or (el.get_attribute("aria-disabled") or "").lower() == "true"
                        or el.get_attribute("disabled") is not None
                    )
                    parent_text = ""
                    try:
                        parent_text = el.locator("xpath=..").inner_text(timeout=300)
                    except Exception:
                        pass
                    context = " ".join([combined, parent_text]).casefold()
                    found.append({
                        "disabled": disabled,
                        "context": context[:500],
                        "text": combined[:150],
                    })
                except Exception:
                    continue

            # Save small diagnostics for Actions logs if the page changes.
            logging.info("Found %d candidate size-L controls", len(found))
            for item in found[:8]:
                logging.info("Size candidate: %s | disabled=%s | context=%s",
                             item["text"], item["disabled"], item["context"])

            if not found:
                raise RuntimeError(
                    "Could not identify the size selector on Zara's page. "
                    "No stock status inferred; inspect the Actions log and update selectors."
                )

            # Fail closed if candidate signals conflict or cannot be interpreted.
            enabled = [x for x in found if not x["disabled"]]
            disabled = [x for x in found if x["disabled"]]
            if enabled and disabled:
                raise RuntimeError(
                    "Conflicting size-L controls found. Cannot safely determine stock."
                )
            if enabled:
                return True
            if disabled:
                # Disabled size control is treated as unavailable only when
                # the exact size control has been identified.
                return False

            raise RuntimeError("Size-L availability is ambiguous.")
        finally:
            browser.close()


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def notify_via_github_issue():
    token = os.environ["GITHUB_TOKEN"]
    repository = os.environ["GITHUB_REPOSITORY"]
    api = f"https://api.github.com/repos/{repository}/issues"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = {
        "title": f"ZARA RESTOCK: {PRODUCT_REFERENCE} — {TARGET_COLOR} — Size {TARGET_SIZE}",
        "body": (
            "The Zara Canada monitor detected the selected size as available.\n\n"
            f"- Product reference: `{PRODUCT_REFERENCE}`\n"
            f"- Colour: {TARGET_COLOR}\n"
            f"- Size: {TARGET_SIZE}\n"
            f"- Product: {PRODUCT_URL}\n\n"
            "Open the product page and verify stock before purchasing."
        ),
        "labels": [],
    }
    response = requests.post(api, headers=headers, json=body, timeout=30)
    response.raise_for_status()
    logging.info("GitHub notification issue created: %s", response.json().get("html_url"))


def main():
    available = inspect_zara()
    state = load_state()
    logging.info("Zara status: %s", "AVAILABLE" if available else "UNAVAILABLE")

    # First successful check records a baseline without generating an alert.
    if "available" not in state:
        state["available"] = available
        save_state(state)
        logging.info("Initial baseline saved; no notification sent.")
        return

    if available and not state["available"]:
        notify_via_github_issue()

    state["available"] = available
    save_state(state)


if __name__ == "__main__":
    main()
