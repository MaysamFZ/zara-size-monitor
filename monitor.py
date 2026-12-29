
import json
import logging
import os
import re
import time
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

PRODUCT_URL = (
    "https://www.zara.com/ca/en/"
    "double-breasted-satin-blazer-dress-p04772229.html"
    "?v1=552240559"
)

PRODUCT_NAME = "Zara Double-Breasted Satin Blazer Dress"
PRODUCT_CODE = "4772/229/251"
TARGET_SIZE = "L"
STATE_FILE = Path("state.json")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def matches_size(value):
    """Match L without accidentally matching labels such as Large."""
    if not value:
        return False

    value = re.sub(r"\s+", " ", value).strip().upper()
    return bool(re.match(r"^L(?:$|[\s(])", value))


def inspect_zara():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        page = browser.new_page(
            locale="en-CA",
            viewport={"width": 1440, "height": 1100}
        )

        logging.info("Opening Zara product page")

        page.goto(
            PRODUCT_URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        page.wait_for_timeout(7000)

        logging.info("Page URL: %s", page.url)
        logging.info("Page title: %s", page.title())

        # Zara's size controls have used these data attributes.
        controls = page.locator(
            "[data-qa-action^='size-']"
        )

        count = controls.count()
        logging.info("Found %s Zara size controls", count)

        candidates = []

        for i in range(count):
            control = controls.nth(i)

            try:
                info = control.evaluate("""el => ({
                    text: (el.innerText || el.textContent || '').trim(),
                    aria: el.getAttribute('aria-label') || '',
                    title: el.getAttribute('title') || '',
                    action: el.getAttribute('data-qa-action') || ''
                })""")

                logging.info("Size control: %s", info)

                labels = [
                    info.get("text", ""),
                    info.get("aria", ""),
                    info.get("title", "")
                ]

                if any(matches_size(label) for label in labels):
                    candidates.append(info)

            except Exception as e:
                logging.warning(
                    "Could not inspect size control %s: %s",
                    i, e
                )

        browser.close()

        if not candidates:
            raise RuntimeError(
                "Size L was not identified. "
                "Zara's page may have changed or blocked automated access. "
                "No availability status inferred."
            )

        statuses = set()

        for candidate in candidates:
            action = candidate.get("action", "").lower()

            if action == "size-in-stock":
                statuses.add("in_stock")

            elif action == "size-low-on-stock":
                statuses.add("in_stock")

            elif action == "size-out-of-stock":
                statuses.add("out_of_stock")

        if len(statuses) != 1:
            raise RuntimeError(
                "Could not determine one unambiguous status for size L. "
                "No availability status inferred."
            )

        return statuses.pop()


def load_state():
    if not STATE_FILE.exists():
        return {}

    try:
        with STATE_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)

        return data if isinstance(data, dict) else {}

    except Exception:
        logging.warning("Could not read previous state")
        return {}


def save_state(status):
    data = {
        "last_status": status,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "product_code": PRODUCT_CODE,
        "size": TARGET_SIZE
    }

    with STATE_FILE.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def send_github_notification():
    token = os.environ.get("GITHUB_TOKEN")
    repository = os.environ.get("GITHUB_REPOSITORY")

    if not token or not repository:
        raise RuntimeError(
            "GitHub token or repository environment variable is missing"
        )

    api_url = (
        "https://api.github.com/repos/"
        f"{repository}/issues"
    )

    payload = {
        "title": "ZARA ALERT: Size L is back in stock!",
        "body": (
            "## Zara stock alert\n\n"
            "**Size L appears to be available again!**\n\n"
            f"Product: {PRODUCT_NAME}\n\n"
            f"Product code: {PRODUCT_CODE}\n\n"
            "Colour: Oyster White\n\n"
            "Size: L\n\n"
            f"[Open Zara product page]({PRODUCT_URL})\n\n"
            "Please verify availability on Zara before purchasing."
        )
    }

    request = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            logging.info(
                "GitHub notification created. HTTP %s",
                response.status
            )

    except urllib.error.HTTPError as e:
        details = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"GitHub notification failed: HTTP {e.code}: {details}"
        )


def main():
    logging.info("Starting Zara Canada size monitor")
    logging.info("Product code: %s", PRODUCT_CODE)
    logging.info("Target size: %s", TARGET_SIZE)

    current_status = inspect_zara()

    logging.info("Detected size L status: %s", current_status)

    previous_state = load_state()
    previous_status = previous_state.get("last_status")

    if previous_status not in ("in_stock", "out_of_stock"):
        logging.info(
            "Establishing initial stock baseline: %s",
            current_status
        )
        save_state(current_status)
        return

    if (
        previous_status == "out_of_stock"
        and current_status == "in_stock"
    ):
        logging.info("SIZE L IS BACK IN STOCK!")

        # Save state only after notification succeeds.
        send_github_notification()
        save_state(current_status)

    elif (
        previous_status == "in_stock"
        and current_status == "out_of_stock"
    ):
        logging.info("Size L is now sold out")
        save_state(current_status)

    else:
        logging.info("No stock status change")
        save_state(current_status)


if __name__ == "__main__":
    main()
