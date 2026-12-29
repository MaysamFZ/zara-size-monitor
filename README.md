# Free Zara Canada size monitor — GitHub Actions only

## Configuration

- Product: Zara Canada Double-Breasted Satin Blazer Dress
- Reference: 4772/229/251
- Product ID in URL: 552240559
- Colour: Oyster White
- Size: L
- Schedule: every 5 minutes
- Third-party stock API: none
- Third-party email/SMTP/SMS provider: none
- Paid service: none

## Notification method

When a transition from unavailable to available is detected, the workflow creates a GitHub Issue in this repository. To receive a phone push notification, install the official GitHub mobile app, sign in to the same account, enable push notifications, and set repository notifications to watch/participating (watch all activity if necessary). This is an in-app GitHub notification, not an SMS.

TELUS Email-to-SMS cannot be used under the no-email-provider requirement: the gateway accepts an email message, so some email-sending service/account is required. TELUS also says the gateway is supported only in a limited capacity and generally blocks URLs.

## GitHub setup

1. Create a **public** GitHub repository, for example `zara-size-monitor`.
2. Upload the contents of this folder, preserving `.github/workflows/zara-monitor.yml`.
3. Ensure the repository's default branch is `main` (or update branch settings).
4. Go to **Settings → Actions → General → Workflow permissions** and allow read/write permissions if required. The workflow explicitly requests `contents: write` and `issues: write`.
5. Go to **Actions → Zara Canada size monitor → Run workflow** to test it manually.
6. Install the GitHub mobile app and enable notifications. Watch the repository so the new restock issue triggers a notification.

No API keys, SMTP credentials, or phone number are needed.

## Important limitations

- This uses browser automation against Zara's public product page, not an official stock API. Zara can change its markup, block automated traffic, or show availability differently. The script deliberately fails closed when it cannot confidently identify the size selector.
- The first successful run records the current state without alerting. An alert is created only on a later unavailable-to-available transition.
- GitHub scheduled workflows support a five-minute minimum interval, but scheduled runs can be delayed or dropped during high load. Public-repository schedules can be disabled after 60 days without repository activity. See GitHub documentation.
- GitHub Actions minutes are free for public repositories using standard GitHub-hosted runners. Public repo source code is visible to everyone; this project contains no secrets.
- This package is prepared but not deployed. The user must create/connect a GitHub repository and upload the files.
