import logging
from datetime import datetime
from typing import Any, Dict

import httpx

import settings
from app.validation import resolve_field_label

logger = logging.getLogger(__name__)


def format_value(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(format_value(item) for item in value) or "-"
    if value in (None, ""):
        return "-"
    return str(value)


async def send_slack_notification(
    form_key: str,
    payload: Dict[str, Any],
    submission_id: str,
    timestamp: datetime,
) -> None:
    if not settings.SLACK_WEBHOOK_URL:
        return

    text_lines = [
        f"*{resolve_field_label(form_key, key)}*: {format_value(value)}"
        for key, value in payload.items()
    ]
    slack_payload = {
        "text": f"New submission `{submission_id}` for `{form_key}`",
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*:inbox_tray: New submission:* `{form_key}`\n"
                        f"*ID:* `{submission_id}`\n"
                        f"_{timestamp.isoformat()}_"
                    ),
                },
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "\n".join(text_lines) or "(empty submission)",
                },
            },
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(settings.SLACK_WEBHOOK_URL, json=slack_payload)
            response.raise_for_status()
    except httpx.HTTPError:
        logger.exception("Failed to post submission to Slack")
