from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List
from urllib.parse import urlparse

from fastapi import HTTPException
from pydantic import RootModel, field_validator

from settings import (
    MAX_SUBMISSION_FIELDS,
    MAX_SUBMISSION_LIST_ITEMS,
    MAX_SUBMISSION_STRING_LENGTH,
)


@dataclass(frozen=True)
class FieldDefinition:
    key: str
    label: str
    required: bool = False
    field_type: str = "text"
    repeatable: bool = False
    options: tuple[str, ...] | None = None


FORM_DEFINITIONS: Dict[str, Dict[str, FieldDefinition]] = {
    "dokument-ma-mit-jinou-dostupnost": {
        "name": FieldDefinition("name", "Jméno", required=True),
        "email": FieldDefinition("email", "E-mail", required=True, field_type="email"),
        "documentUrl": FieldDefinition(
            "documentUrl", "Odkaz na dokument", required=True, field_type="url"
        ),
        "rquestedAccess": FieldDefinition(
            "rquestedAccess",
            "Požadovaná dostupnost",
            required=True,
            field_type="select",
            options=("public", "dnnt", "restricted"),
        ),
        "reason": FieldDefinition(
            "reason",
            "Zdůvodnění požadavku",
            required=True,
            field_type="textarea",
        ),
    },
    "mam-problem-s-vyhledavanim-v-textu-dokumentu": {
        "name": FieldDefinition("name", "Jméno", required=True),
        "email": FieldDefinition("email", "E-mail", required=True, field_type="email"),
        "documentUrl": FieldDefinition(
            "documentUrl", "Odkaz na dokument", required=True, field_type="url"
        ),
        "reason": FieldDefinition(
            "reason", "Popište problém", required=True, field_type="textarea"
        ),
    },
    "formular-pro-navrh-dnnt": {
        "name": FieldDefinition("name", "Jméno", required=True),
        "email": FieldDefinition("email", "E-mail", required=True, field_type="email"),
        "publicationInfo": FieldDefinition(
            "publicationInfo", "Rok vydání", field_type="number"
        ),
        "documentUrl": FieldDefinition(
            "documentUrl", "Odkaz na dokument", required=True, field_type="url"
        ),
    },
    "chci-pouzit-casti-dokumentu-ve-sve-publikaci": {
        "name": FieldDefinition("name", "Jméno", required=True),
        "email": FieldDefinition("email", "E-mail", required=True, field_type="email"),
        "documentUrl": FieldDefinition(
            "documentUrl",
            "Odkaz na stranu dokumentu",
            required=True,
            field_type="url",
            repeatable=True,
        ),
        "intendedUse": FieldDefinition(
            "intendedUse",
            "Způsob použití",
            required=True,
            field_type="select",
            options=("commercial", "non-commercial"),
        ),
        "reason": FieldDefinition(
            "reason", "Doplňující informace", field_type="textarea"
        ),
    },
    "formular-pro-nahlaseni-obsahove-chyby": {
        "name": FieldDefinition("name", "Jméno", required=True),
        "email": FieldDefinition("email", "E-mail", required=True, field_type="email"),
        "documentUrl": FieldDefinition(
            "documentUrl", "Odkaz na dokument", required=True, field_type="url"
        ),
        "reason": FieldDefinition(
            "reason", "Popište obsahovou chybu", required=True, field_type="textarea"
        ),
    },
}

META_FIELDS = {
    "formName",
    "formSlug",
    "formKey",
    "form_key",
    "formId",
    "form_slug",
    "slug",
}


class SubmissionPayload(RootModel[Dict[str, Any]]):

    @classmethod
    def _validate_value(cls, value: Any) -> Any:
        if value is None:
            return value

        if isinstance(value, (bool, int, float)):
            return value

        if isinstance(value, str):
            if len(value) > MAX_SUBMISSION_STRING_LENGTH:
                raise ValueError(
                    f"String values must be at most {MAX_SUBMISSION_STRING_LENGTH} characters"
                )
            return value

        if isinstance(value, list):
            if len(value) > MAX_SUBMISSION_LIST_ITEMS:
                raise ValueError(
                    f"Lists must not exceed {MAX_SUBMISSION_LIST_ITEMS} items"
                )
            return [cls._validate_value(item) for item in value]

        raise ValueError("Unsupported value type in submission payload")

    @field_validator("root")
    @classmethod
    def validate_payload(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")

        if len(payload) > MAX_SUBMISSION_FIELDS:
            raise ValueError(
                f"Too many fields in submission (max {MAX_SUBMISSION_FIELDS})"
            )

        validated: Dict[str, Any] = {}
        for raw_key, raw_value in payload.items():
            if not isinstance(raw_key, str):
                raise ValueError("All field names must be strings")
            key = raw_key.strip()
            if not key:
                raise ValueError("Field names cannot be empty")
            validated[key] = cls._validate_value(raw_value)

        return validated


def resolve_form_key(payload: Dict[str, Any]) -> str:
    for candidate in (
        payload.get("formKey"),
        payload.get("form_key"),
        payload.get("formSlug"),
        payload.get("form_slug"),
        payload.get("slug"),
        payload.get("formId"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return "unknown-form"


def resolve_field_label(form_key: str, key: str) -> str:
    form_def = FORM_DEFINITIONS.get(form_key)
    if not form_def:
        return key
    field_def = form_def.get(key)
    return field_def.label if field_def else key


def _validate_email(value: str) -> str:
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        raise ValueError("Invalid email address")
    return value


def _validate_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")
    return value


def _validate_number(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("Invalid number")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Invalid number")
        return int(cleaned)
    raise ValueError("Invalid number")


def _coerce_string(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    raise ValueError("Invalid string value")


def _validate_field_value(field: FieldDefinition, value: Any) -> Any:
    if field.field_type == "number":
        return _validate_number(value)

    string_value = _coerce_string(value)
    if not string_value:
        return ""

    if field.field_type == "email":
        return _validate_email(string_value)
    if field.field_type == "url":
        return _validate_url(string_value)
    if field.field_type == "select" and field.options:
        if string_value not in field.options:
            raise ValueError("Invalid selection")

    return string_value


def sanitize_submission_payload(payload: Dict[str, Any]) -> tuple[str, Dict[str, Any]]:
    form_key = resolve_form_key(payload)
    form_def = FORM_DEFINITIONS.get(form_key)
    if not form_def:
        raise HTTPException(status_code=400, detail="Unknown form")

    allowed_keys = set(form_def.keys()) | META_FIELDS
    unexpected = sorted(key for key in payload.keys() if key not in allowed_keys)
    if unexpected:
        raise HTTPException(
            status_code=400,
            detail=f"Unexpected fields: {', '.join(unexpected)}",
        )

    cleaned: Dict[str, Any] = {}
    errors: List[str] = []

    for key, field in form_def.items():
        raw_value = payload.get(key)

        if raw_value is None or raw_value == "" or raw_value == []:
            if field.required:
                errors.append(f"Missing required field: {key}")
            continue

        if field.repeatable:
            if not isinstance(raw_value, list):
                errors.append(f"Field must be a list: {key}")
                continue
            items: List[Any] = []
            for item in raw_value:
                try:
                    cleaned_item = _validate_field_value(field, item)
                except ValueError as exc:
                    errors.append(f"Invalid value for field: {key} ({exc})")
                    break
                if cleaned_item != "":
                    items.append(cleaned_item)
            if field.required and not items:
                errors.append(f"Missing required field: {key}")
                continue
            if items:
                cleaned[key] = items
            continue

        if isinstance(raw_value, list):
            errors.append(f"Field must not be a list: {key}")
            continue

        try:
            cleaned_value = _validate_field_value(field, raw_value)
        except ValueError as exc:
            errors.append(f"Invalid value for field: {key} ({exc})")
            continue

        if cleaned_value == "":
            if field.required:
                errors.append(f"Missing required field: {key}")
            continue

        cleaned[key] = cleaned_value

    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))

    return form_key, cleaned
