"""Best-effort Amazon SNS notifications for Blanket Run events."""

import logging
import os
from typing import Any

import boto3

logger = logging.getLogger(__name__)

_MAX_SNS_SUBJECT_LEN = 100


def get_sns_topic_arn() -> str:
    """Return the configured SNS topic ARN, or an empty string if disabled."""
    return os.environ.get("SNS_TOPIC_ARN", "").strip()


def get_sns_client() -> Any:
    """Create a boto3 SNS client."""
    return boto3.client("sns")


def _clean_subject(subject: str) -> str:
    single_line = " ".join(subject.split())
    return single_line[:_MAX_SNS_SUBJECT_LEN] or "Blanket Run notification"


def publish_notification(
    subject: str,
    message: str,
    *,
    topic_arn: str | None = None,
    client: Any | None = None,
) -> bool:
    """Publish a message to SNS on a best-effort basis; never raises on failure."""
    arn = get_sns_topic_arn() if topic_arn is None else topic_arn.strip()
    if not arn:
        return False

    clean_subject = _clean_subject(subject)
    try:
        sns_client = client if client is not None else get_sns_client()
        sns_client.publish(
            TopicArn=arn,
            Subject=clean_subject,
            Message=message,
        )
        return True
    except Exception:
        logger.warning(
            "Failed to publish SNS notification (%s)",
            clean_subject,
            exc_info=True,
        )
        return False


def notify_claim_created(claim: dict[str, Any]) -> bool:
    """Send a concise best-effort SNS notification for a newly created claim."""
    qty = claim.get("qty")
    item = claim.get("item", "items")
    point_id = claim.get("pointId", "unknown")
    shelter_id = claim.get("shelterId", "unknown")
    volunteer = claim.get("volunteer", "volunteer")

    subject = f"Blanket Run: Claimed {qty} {item}"
    message = f"New claim: {volunteer} claimed {qty} {item} from {point_id} for {shelter_id}."
    return publish_notification(subject, message)


def notify_request_updated(request: dict[str, Any]) -> bool:
    """Send a concise best-effort SNS notification for an updated shelter request."""
    shelter_id = request.get("shelterId", "unknown")
    shelter_name = request.get("shelterName") or shelter_id
    item = request.get("item", "items")
    needed = request.get("needed")
    remaining = request.get("remaining")
    version = request.get("version")
    last_change = request.get("lastChange")

    subject = f"Blanket Run: Request updated ({shelter_id} {item})"
    if isinstance(last_change, dict) and "from" in last_change and "to" in last_change:
        change_text = f"changed from {last_change['from']} to {last_change['to']}"
    else:
        change_text = f"set to {needed}"

    message = (
        f"Request updated for {shelter_name} ({shelter_id}): "
        f"{item} needed {change_text} "
        f"(remaining: {remaining}, version: {version})."
    )
    return publish_notification(subject, message)
