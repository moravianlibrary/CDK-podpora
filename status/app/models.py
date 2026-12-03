import hashlib
import json
import re
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

LIBRARY_ID_RE = re.compile(r"^[a-z0-9_-]{2,32}$")
SHELL_ID = "__shell__"

Tier = Literal["critical", "major", "minor"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Thresholds(Strict):
    meta_warn_sec: float = 1.5
    meta_fail_sec: float = 5.0
    image_warn_sec: float = 3.0
    image_fail_sec: float = 8.0
    visual_warn_sec: float = 5.0
    visual_fail_sec: float = 20.0
    home_warn_sec: float = 4.0
    home_fail_sec: float = 15.0
    search_warn_sec: float = 6.0
    search_fail_sec: float = 20.0
    image_min_bytes: int = 2048

    @model_validator(mode="after")
    def _ordered(self):
        for warn, fail, name in (
            (self.meta_warn_sec, self.meta_fail_sec, "meta"),
            (self.image_warn_sec, self.image_fail_sec, "image"),
            (self.visual_warn_sec, self.visual_fail_sec, "visual"),
            (self.home_warn_sec, self.home_fail_sec, "home"),
            (self.search_warn_sec, self.search_fail_sec, "search"),
        ):
            if warn >= fail:
                raise ValueError(f"{name}_warn_sec must be lower than {name}_fail_sec")
        return self


class RectRoi(Strict):
    mode: Literal["rect"] = "rect"
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(gt=0)
    h: int = Field(gt=0)

    def resolve(self, _viewport=None):
        return (self.x, self.y, self.w, self.h)


class CenterRoi(Strict):
    mode: Literal["center"]
    w: int = Field(gt=0)
    h: int = Field(gt=0)
    viewport_rect: List[int] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def _fits(self):
        _, _, vw, vh = self.viewport_rect
        if vw <= 0 or vh <= 0:
            raise ValueError("viewport_rect width and height must be positive")
        if self.w > vw or self.h > vh:
            raise ValueError("center ROI does not fit inside viewport_rect")
        return self

    def resolve(self, _viewport=None):
        vx, vy, vw, vh = self.viewport_rect
        return (vx + (vw - self.w) // 2, vy + (vh - self.h) // 2, self.w, self.h)


class AutoRoi(Strict):
    mode: Literal["auto"]
    w: int = Field(gt=0)
    h: int = Field(gt=0)
    viewport_rect: List[int] = Field(min_length=4, max_length=4)
    step: int = Field(default=40, gt=0)
    min_std: float = Field(default=15.0, ge=0)

    @model_validator(mode="after")
    def _fits(self):
        _, _, vw, vh = self.viewport_rect
        if vw <= 0 or vh <= 0:
            raise ValueError("viewport_rect width and height must be positive")
        if self.w > vw or self.h > vh:
            raise ValueError("auto ROI does not fit inside viewport_rect")
        return self

    def resolve(self, _viewport=None):
        vx, vy, vw, vh = self.viewport_rect
        return (vx + (vw - self.w) // 2, vy + (vh - self.h) // 2, self.w, self.h)


Roi = RectRoi | CenterRoi | AutoRoi


class RoiPair(Strict):
    test: Roi
    main: Roi


class RoiOverride(Strict):
    test: Optional[Roi] = None
    main: Optional[Roi] = None


class SampleDoc(Strict):
    portal_url: str
    uuid: str
    page_uuid: Optional[str] = None


class Probes(Strict):
    item_url: str
    image_url: str
    item_expect_json_key: Optional[str] = None
    headers: Dict[str, str] = Field(default_factory=dict)


class LibraryEntry(Strict):
    id: str
    label: str
    short_label: Optional[str] = None
    tier: Tier = "major"
    weight: Optional[float] = Field(default=None, gt=0)
    enabled: bool = True
    logo_url: Optional[str] = None
    site_url: Optional[str] = None
    cdk_collection: Optional[str] = None
    sample_doc: SampleDoc
    probes: Probes
    roi: Optional[RoiOverride] = None
    thresholds: Optional[Dict[str, float]] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def _valid_id(self):
        if not LIBRARY_ID_RE.match(self.id):
            raise ValueError(f"invalid library id {self.id!r}; must match {LIBRARY_ID_RE.pattern}")
        if self.id == SHELL_ID:
            raise ValueError(f"library id {SHELL_ID!r} is reserved")
        return self


class SearchProbeTemplate(Strict):
    url: str
    q_template: str
    fq: str
    wt: str = "json"
    fl: str
    facet: bool = True
    facet_mincount: int = 1
    facet_fields: List[str] = Field(min_length=1)
    facet_threads: int = -1
    sort: str = "score desc"
    start: int = 0
    rows: int = 60

    @model_validator(mode="after")
    def _query_placeholders(self):
        if "{term}" not in self.q_template or "{ascii_term}" not in self.q_template:
            raise ValueError("q_template must contain {term} and {ascii_term}")
        return self


class ShellEntry(Strict):
    home_url: str
    search_api_url: Optional[str] = None
    search_min_results: int = 1
    search_results_json_path: Optional[str] = None
    search_request_template: Optional[SearchProbeTemplate] = None
    search_terms: List[str] = Field(default_factory=list)
    roi: Optional[RoiOverride] = None
    thresholds: Optional[Dict[str, float]] = None

    @model_validator(mode="after")
    def _search_terms_for_template(self):
        if self.search_request_template and not self.search_terms:
            raise ValueError("search_terms are required when search_request_template is set")
        if any(not term.strip() for term in self.search_terms):
            raise ValueError("search_terms must not contain empty terms")
        if len(set(self.search_terms)) != len(self.search_terms):
            raise ValueError("search_terms must be unique")
        return self


class Portal(Strict):
    base_url: str
    label: str = "Portál CDK"
    api_base_url: Optional[str] = None
    index_facet_url: Optional[str] = None
    index_facet_field: str = "cdk.collection"
    index_collapse_ratio: float = Field(default=0.5, gt=0, le=1)
    shell: ShellEntry


class RawConfig(Strict):
    version: int = 1
    portal: Portal
    roi_defaults: RoiPair
    thresholds_defaults: Thresholds = Field(default_factory=Thresholds)
    tier_weights: Dict[str, float] = Field(
        default_factory=lambda: {"critical": 3.0, "major": 2.0, "minor": 1.0}
    )
    libraries: List[LibraryEntry]

    @model_validator(mode="after")
    def _consistent(self):
        seen = set()
        for lib in self.libraries:
            if lib.id in seen:
                raise ValueError(f"duplicate library id {lib.id!r}")
            seen.add(lib.id)
            if lib.tier not in self.tier_weights:
                raise ValueError(f"library {lib.id!r} has tier {lib.tier!r} with no tier_weights entry")
            if not lib.sample_doc.portal_url.startswith(self.portal.base_url):
                raise ValueError(
                    f"library {lib.id!r} sample_doc.portal_url must start with portal.base_url"
                )
        if not any(lib.enabled for lib in self.libraries):
            raise ValueError("at least one library must be enabled")
        return self


class LibraryConfig:
    __slots__ = (
        "id",
        "label",
        "short_label",
        "tier",
        "weight",
        "enabled",
        "logo_url",
        "site_url",
        "sample_doc",
        "probes",
        "cdk_collection",
        "roi_test",
        "roi_main",
        "roi_test_spec",
        "roi_main_spec",
        "thresholds",
        "config_hash",
    )

    def __init__(self, entry: LibraryEntry, raw: RawConfig):
        self.id = entry.id
        self.label = entry.label
        self.short_label = entry.short_label or entry.label
        self.tier = entry.tier
        self.weight = entry.weight if entry.weight is not None else raw.tier_weights[entry.tier]
        self.enabled = entry.enabled
        self.logo_url = entry.logo_url
        self.site_url = entry.site_url
        self.sample_doc = entry.sample_doc
        self.probes = entry.probes
        self.cdk_collection = entry.cdk_collection or entry.id

        override = entry.roi or RoiOverride()
        self.roi_test_spec = override.test or raw.roi_defaults.test
        self.roi_main_spec = override.main or raw.roi_defaults.main
        self.roi_test = self.roi_test_spec.resolve()
        self.roi_main = self.roi_main_spec.resolve()
        self.thresholds = _merge_thresholds(raw.thresholds_defaults, entry.thresholds)
        self.config_hash = _hash(
            {
                "doc": entry.sample_doc.model_dump(),
                "probes": entry.probes.model_dump(),
                "roi_test": self.roi_test,
                "roi_main": self.roi_main,
            }
        )

    @property
    def doc_url(self) -> str:
        return self.sample_doc.portal_url


class ShellConfig:
    __slots__ = (
        "id",
        "label",
        "base_url",
        "home_url",
        "search_api_url",
        "search_min_results",
        "search_results_json_path",
        "search_request_template",
        "search_terms",
        "roi_test",
        "roi_main",
        "roi_test_spec",
        "roi_main_spec",
        "thresholds",
        "config_hash",
    )

    def __init__(self, raw: RawConfig):
        shell = raw.portal.shell
        self.id = SHELL_ID
        self.label = raw.portal.label
        self.base_url = raw.portal.base_url
        self.home_url = shell.home_url
        self.search_api_url = shell.search_api_url
        self.search_min_results = shell.search_min_results
        self.search_results_json_path = shell.search_results_json_path
        self.search_request_template = shell.search_request_template
        self.search_terms = tuple(shell.search_terms)

        override = shell.roi or RoiOverride()
        self.roi_test_spec = override.test or raw.roi_defaults.test
        self.roi_main_spec = override.main or raw.roi_defaults.main
        self.roi_test = self.roi_test_spec.resolve()
        self.roi_main = self.roi_main_spec.resolve()
        self.thresholds = _merge_thresholds(raw.thresholds_defaults, shell.thresholds)
        self.config_hash = _hash(
            {"home": self.home_url, "search": self.search_api_url, "roi_test": self.roi_test}
        )


def _merge_thresholds(defaults: Thresholds, override: Optional[Dict[str, float]]) -> Thresholds:
    if not override:
        return defaults
    unknown = set(override) - set(Thresholds.model_fields)
    if unknown:
        raise ValueError(f"unknown threshold keys: {sorted(unknown)}")
    return Thresholds(**{**defaults.model_dump(), **override})


def _hash(payload) -> str:
    blob = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]
