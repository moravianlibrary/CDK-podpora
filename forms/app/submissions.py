import json
import uuid
from datetime import datetime
from typing import Any, Dict, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel

import settings
from app.auth import require_admin_token
from app.constants import DEFAULT_STATUS, RESOLVED_STATUS, VALID_STATUSES
from app.rate_limit import enforce_submit_rate_limit
from app.slack import send_slack_notification
from app.storage import (
    read_submissions,
    store_submission,
    submission_exists,
    update_submission_status,
)
from app.validation import SubmissionPayload, sanitize_submission_payload

router = APIRouter()


class StatusUpdateRequest(BaseModel):
    status: str
    resolver: str | None = None
    resolution_method: str | None = None


@router.post("/submit")
async def submit(
    payload: SubmissionPayload,
    request: Request,
    background_tasks: BackgroundTasks,
) -> Dict[str, str]:
    await enforce_submit_rate_limit(request)

    form_key, cleaned_payload = sanitize_submission_payload(payload.root)
    encoded_payload = json.dumps(cleaned_payload, ensure_ascii=False)
    if len(encoded_payload.encode("utf-8")) > settings.MAX_SUBMISSION_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Payload too large",
        )

    submission_id = uuid.uuid4().hex
    timestamp = datetime.now(settings.LOCAL_TIMEZONE)
    await store_submission(
        {
            "submission_id": submission_id,
            "form": form_key,
            "submitted_at": timestamp.isoformat(),
            "data": cleaned_payload,
            "status": DEFAULT_STATUS,
            "resolved_at": None,
            "resolver": None,
            "resolution_method": None,
        }
    )
    if settings.SLACK_WEBHOOK_URL:
        background_tasks.add_task(
            send_slack_notification,
            form_key,
            cleaned_payload,
            submission_id,
            timestamp,
        )
    return {"status": "ok", "submission_id": submission_id}


@router.get("/submission-status/{submission_id}")
async def submission_status(submission_id: str) -> Dict[str, bool]:
    return {"exists": await submission_exists(submission_id)}


@router.get("/admin/submissions", dependencies=[Depends(require_admin_token)])
async def list_submissions(status: str | None = None) -> Dict[str, List[Dict[str, Any]]]:
    return {"submissions": await read_submissions(status)}


@router.post(
    "/admin/submissions/{submission_id}/status",
    dependencies=[Depends(require_admin_token)],
)
async def set_submission_status(
    submission_id: str, payload: StatusUpdateRequest
) -> Dict[str, Any]:
    desired_status = payload.status.strip()
    if desired_status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status value")

    resolved = desired_status == RESOLVED_STATUS
    resolver = (payload.resolver or "").strip()
    resolution_method = (payload.resolution_method or "").strip()
    if resolved and (not resolver or not resolution_method):
        raise HTTPException(
            status_code=400,
            detail="Resolver and resolution method are required for resolved submissions",
        )

    resolved_at = datetime.now(settings.LOCAL_TIMEZONE).isoformat() if resolved else None
    resolver_value = resolver if resolved else None
    resolution_method_value = resolution_method if resolved else None

    updated = await update_submission_status(
        submission_id,
        desired_status,
        resolved_at,
        resolver_value,
        resolution_method_value,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Submission not found")

    return {
        "status": "ok",
        "submission_id": submission_id,
        "new_status": desired_status,
        "resolved_at": resolved_at,
        "resolver": resolver_value,
        "resolution_method": resolution_method_value,
    }
