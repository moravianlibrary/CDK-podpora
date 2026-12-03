import copy
import json

import pytest

from app.library_registry import ConfigError, LibraryRegistry, StaticFileSource
from app.models import RawConfig

BASE = {
    "version": 1,
    "portal": {
        "base_url": "https://cdk.example.cz",
        "label": "Portál CDK",
        "shell": {"home_url": "https://cdk.example.cz/", "search_api_url": None},
    },
    "roi_defaults": {
        "test": {"mode": "rect", "x": 0, "y": 0, "w": 320, "h": 56},
        "main": {"mode": "center", "w": 200, "h": 200, "viewport_rect": [360, 120, 1200, 900]},
    },
    "tier_weights": {"critical": 3.0, "major": 2.0, "minor": 1.0},
    "libraries": [
        {
            "id": "mzk",
            "label": "Moravská zemská knihovna",
            "tier": "critical",
            "sample_doc": {
                "portal_url": "https://cdk.example.cz/view/uuid:1",
                "uuid": "uuid:1",
            },
            "probes": {
                "item_url": "https://k.mzk.cz/item/uuid:1",
                "image_url": "https://k.mzk.cz/image/uuid:1",
            },
        }
    ],
}


def write(tmp_path, payload, name="libraries.json"):
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


def test_defaults_resolve():
    cfg = RawConfig.model_validate(BASE)
    from app.models import LibraryConfig

    lib = LibraryConfig(cfg.libraries[0], cfg)
    assert lib.weight == 3.0
    assert lib.short_label == "Moravská zemská knihovna"
    assert lib.roi_test == (0, 0, 320, 56)
    assert lib.roi_main == (360 + (1200 - 200) // 2, 120 + (900 - 200) // 2, 200, 200)
    assert lib.thresholds.meta_warn_sec == 1.5


def test_explicit_weight_overrides_tier():
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["weight"] = 7.5
    cfg = RawConfig.model_validate(payload)
    from app.models import LibraryConfig

    assert LibraryConfig(cfg.libraries[0], cfg).weight == 7.5


def test_threshold_override_deep_merges():
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["thresholds"] = {"image_fail_sec": 20.0}
    cfg = RawConfig.model_validate(payload)
    from app.models import LibraryConfig

    lib = LibraryConfig(cfg.libraries[0], cfg)
    assert lib.thresholds.image_fail_sec == 20.0
    assert lib.thresholds.meta_warn_sec == 1.5


def test_unknown_threshold_key_is_rejected():
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["thresholds"] = {"nonsense_sec": 1.0}
    cfg = RawConfig.model_validate(payload)
    from app.models import LibraryConfig

    with pytest.raises(ValueError, match="unknown threshold keys"):
        LibraryConfig(cfg.libraries[0], cfg)


@pytest.mark.parametrize("bad_id", ["MZK", "a", "has space", "../etc", "x" * 33, "__shell__"])
def test_invalid_ids_are_rejected(bad_id):
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["id"] = bad_id
    with pytest.raises(Exception):
        RawConfig.model_validate(payload)


def test_duplicate_ids_are_rejected():
    payload = copy.deepcopy(BASE)
    payload["libraries"].append(copy.deepcopy(payload["libraries"][0]))
    with pytest.raises(Exception, match="duplicate library id"):
        RawConfig.model_validate(payload)


def test_portal_url_must_match_base_url():
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["sample_doc"]["portal_url"] = "https://elsewhere.cz/view/uuid:1"
    with pytest.raises(Exception, match="portal.base_url"):
        RawConfig.model_validate(payload)


def test_tier_without_weight_entry_is_rejected():
    payload = copy.deepcopy(BASE)
    payload["tier_weights"] = {"major": 2.0, "minor": 1.0}
    with pytest.raises(Exception, match="tier_weights"):
        RawConfig.model_validate(payload)


def test_all_libraries_disabled_is_rejected():
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["enabled"] = False
    with pytest.raises(Exception, match="at least one library must be enabled"):
        RawConfig.model_validate(payload)


def test_unknown_field_is_rejected():
    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["typo_field"] = 1
    with pytest.raises(Exception):
        RawConfig.model_validate(payload)


def test_center_roi_larger_than_viewport_is_rejected():
    payload = copy.deepcopy(BASE)
    payload["roi_defaults"]["main"]["w"] = 5000
    with pytest.raises(Exception, match="does not fit"):
        RawConfig.model_validate(payload)


def test_missing_file_raises_config_error(tmp_path):
    with pytest.raises(ConfigError):
        StaticFileSource(str(tmp_path / "nope.json")).fetch()


def test_malformed_json_raises_config_error(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid JSON"):
        StaticFileSource(str(path)).fetch()


def test_reload_reports_added_removed_and_rebaseline(tmp_path):
    path = write(tmp_path, BASE)
    registry = LibraryRegistry(StaticFileSource(path))
    registry.load()
    assert registry.ids() == ["mzk"]

    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["sample_doc"]["uuid"] = "uuid:changed"
    payload["libraries"].append(
        {
            "id": "nkp",
            "label": "Národní knihovna",
            "tier": "major",
            "sample_doc": {"portal_url": "https://cdk.example.cz/view/uuid:2", "uuid": "uuid:2"},
            "probes": {
                "item_url": "https://k.nkp.cz/item/uuid:2",
                "image_url": "https://k.nkp.cz/image/uuid:2",
            },
        }
    )
    write(tmp_path, payload)

    report = registry.reload()
    assert report.ok
    assert report.added == ["nkp"]
    assert report.removed == []
    assert report.changed == ["mzk"]
    assert report.rebaseline == ["mzk"]
    assert sorted(registry.ids()) == ["mzk", "nkp"]


def test_reload_rejects_bad_config_and_keeps_the_old_one(tmp_path):
    path = write(tmp_path, BASE)
    registry = LibraryRegistry(StaticFileSource(path))
    registry.load()

    broken = copy.deepcopy(BASE)
    broken["libraries"][0]["id"] = "NOPE!"
    write(tmp_path, broken)

    report = registry.reload()
    assert not report.ok
    assert report.errors
    assert registry.ids() == ["mzk"]


def test_weight_only_change_is_changed_but_not_rebaseline(tmp_path):
    path = write(tmp_path, BASE)
    registry = LibraryRegistry(StaticFileSource(path))
    registry.load()

    payload = copy.deepcopy(BASE)
    payload["libraries"][0]["weight"] = 9.0
    write(tmp_path, payload)

    report = registry.reload()
    assert report.changed == ["mzk"]
    assert report.rebaseline == []


def test_shipped_config_is_valid():
    from settings import LIBRARIES_CONFIG_PATH

    registry = LibraryRegistry(StaticFileSource(LIBRARIES_CONFIG_PATH))
    registry.load()
    assert registry.ids()
    assert registry.shell.home_url.startswith(registry.raw.portal.base_url)
