import datetime
import json
import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2

import settings
from app.models import LIBRARY_ID_RE, SHELL_ID
from app.visual import crop

CURRENT_FILE = "current.json"
KINDS = ("baseline", "test", "main")


@dataclass
class BaselineRef:
    path: str
    captured_at: str
    roi_test: Tuple[int, int, int, int]
    roi_main: Tuple[int, int, int, int]
    doc_url: str
    config_hash: str
    main_std: float = 0.0

    @property
    def age_days(self) -> float:
        try:
            captured = datetime.datetime.fromisoformat(self.captured_at)
        except ValueError:
            return 0.0
        return (datetime.datetime.now() - captured).total_seconds() / 86400.0

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "captured_at": self.captured_at,
            "roi_test": list(self.roi_test),
            "roi_main": list(self.roi_main),
            "doc_url": self.doc_url,
            "config_hash": self.config_hash,
            "main_std": self.main_std,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "BaselineRef":
        return cls(
            path=payload["path"],
            captured_at=payload["captured_at"],
            roi_test=tuple(payload["roi_test"]),
            roi_main=tuple(payload["roi_main"]),
            doc_url=payload.get("doc_url", ""),
            config_hash=payload.get("config_hash", ""),
            main_std=payload.get("main_std", 0.0),
        )


def _safe_id(entity_id: str) -> str:
    if entity_id != SHELL_ID and not LIBRARY_ID_RE.match(entity_id):
        raise ValueError(f"unsafe entity id {entity_id!r}")
    return entity_id


def entity_dir(entity_id: str, base_dir: Optional[str] = None) -> str:
    base = base_dir or settings.BASELINE_DIR
    return os.path.join(base, _safe_id(entity_id))


def refine_main_roi(image, spec, fallback: Tuple[int, int, int, int]):
    if image is None or getattr(spec, "mode", None) != "auto":
        return fallback, _std_of(image, fallback)

    vx, vy, vw, vh = spec.viewport_rect
    height, width = image.shape[:2]
    vx, vy = max(0, vx), max(0, vy)
    vw, vh = min(vw, width - vx), min(vh, height - vy)
    if vw < spec.w or vh < spec.h:
        return fallback, _std_of(image, fallback)

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    best_score = -1.0
    best_roi = fallback
    for y in range(vy, vy + vh - spec.h + 1, spec.step):
        for x in range(vx, vx + vw - spec.w + 1, spec.step):
            score = float(gray[y : y + spec.h, x : x + spec.w].std())
            if score > best_score:
                best_score = score
                best_roi = (x, y, spec.w, spec.h)
    return best_roi, round(best_score, 2)


def _std_of(image, roi) -> float:
    patch = crop(image, roi)
    if patch is None:
        return 0.0
    return round(float(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).std()), 2)


def save_baseline(entity_id: str, image, config, base_dir: Optional[str] = None) -> BaselineRef:
    directory = entity_dir(entity_id, base_dir)
    os.makedirs(directory, exist_ok=True)

    roi_test = config.roi_test
    roi_main, main_std = refine_main_roi(image, config.roi_main_spec, config.roi_main)

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(directory, f"{stamp}.png")
    cv2.imwrite(path, image)
    for kind, roi in (("TEST", roi_test), ("MAIN", roi_main)):
        patch = crop(image, roi)
        if patch is not None:
            cv2.imwrite(os.path.join(directory, f"{stamp}_{kind}.png"), patch)

    ref = BaselineRef(
        path=path,
        captured_at=datetime.datetime.now().replace(microsecond=0).isoformat(),
        roi_test=tuple(roi_test),
        roi_main=tuple(roi_main),
        doc_url=getattr(config, "doc_url", getattr(config, "home_url", "")),
        config_hash=config.config_hash,
        main_std=main_std,
    )
    with open(os.path.join(directory, CURRENT_FILE), "w", encoding="utf-8") as f:
        json.dump(ref.to_dict(), f, ensure_ascii=False, indent=2)
    prune(entity_id, base_dir)
    return ref


def load_baseline(entity_id: str, base_dir: Optional[str] = None) -> Optional[BaselineRef]:
    pointer = os.path.join(entity_dir(entity_id, base_dir), CURRENT_FILE)
    if not os.path.exists(pointer):
        return None
    try:
        with open(pointer, "r", encoding="utf-8") as f:
            ref = BaselineRef.from_dict(json.load(f))
    except (ValueError, KeyError, OSError):
        return None
    return ref if os.path.exists(ref.path) else None


def load_image(ref: BaselineRef):
    return cv2.imread(ref.path) if ref and os.path.exists(ref.path) else None


def is_stale(ref: Optional[BaselineRef], config) -> Optional[str]:
    from app.staleness import staggered_max_age_days

    if ref is None:
        return "missing"
    if ref.config_hash != config.config_hash:
        return "config_changed"
    if ref.age_days > staggered_max_age_days(config.id):
        return "too_old"
    return None


def captures(entity_id: str, base_dir: Optional[str] = None) -> List[str]:
    directory = entity_dir(entity_id, base_dir)
    if not os.path.isdir(directory):
        return []
    names = [
        n
        for n in os.listdir(directory)
        if n.endswith(".png") and "_TEST" not in n and "_MAIN" not in n
    ]
    return sorted(names, reverse=True)


def prune(entity_id: str, base_dir: Optional[str] = None, keep: Optional[int] = None) -> None:
    keep = settings.BASELINE_KEEP if keep is None else keep
    directory = entity_dir(entity_id, base_dir)
    for name in captures(entity_id, base_dir)[keep:]:
        stem = os.path.splitext(name)[0]
        for suffix in ("", "_TEST", "_MAIN"):
            candidate = os.path.join(directory, f"{stem}{suffix}.png")
            if os.path.exists(candidate):
                os.remove(candidate)


def asset_path(entity_id: str, kind: str, base_dir: Optional[str] = None) -> Optional[str]:
    if kind not in KINDS:
        raise ValueError(f"invalid kind {kind!r}; use one of {KINDS}")
    ref = load_baseline(entity_id, base_dir)
    if ref is None:
        return None
    if kind == "baseline":
        return ref.path
    stem, ext = os.path.splitext(ref.path)
    candidate = f"{stem}_{'TEST' if kind == 'test' else 'MAIN'}{ext}"
    return candidate if os.path.exists(candidate) else None


def crops_manifest(entity_id: str, base_dir: Optional[str] = None) -> dict:
    ref = load_baseline(entity_id, base_dir)
    if ref is None:
        return {"capturedAt": None, "crops": []}
    labels = {
        "baseline": "Celá stránka",
        "test": "Kontrolní oblast (portál)",
        "main": "Hlavní oblast (dokument)",
    }
    crops = []
    for kind in KINDS:
        if asset_path(entity_id, kind, base_dir):
            crops.append(
                {
                    "kind": kind,
                    "label": labels[kind],
                    "url": f"/admin/entity/{entity_id}/baseline/{kind}",
                    "capturedAt": ref.captured_at,
                }
            )
    return {
        "capturedAt": ref.captured_at,
        "roiTest": list(ref.roi_test),
        "roiMain": list(ref.roi_main),
        "mainStd": ref.main_std,
        "crops": crops,
    }
