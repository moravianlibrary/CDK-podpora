import json
import os

import cv2
import numpy as np
import pytest

from app.baselines import (
    BaselineRef,
    asset_path,
    captures,
    crops_manifest,
    is_stale,
    load_baseline,
    refine_main_roi,
    save_baseline,
)
from app.models import AutoRoi, CenterRoi, RectRoi
from app.visual import crop, is_region_similar, region_similarity


class FakeConfig:
    def __init__(self, roi_main_spec, roi_test=(0, 0, 40, 20), config_hash="hash1"):
        self.id = "mzk"
        self.roi_test = roi_test
        self.roi_main_spec = roi_main_spec
        self.roi_main = roi_main_spec.resolve()
        self.config_hash = config_hash
        self.doc_url = "https://cdk.example.cz/view/uuid:1"


def flat_image(w=400, h=300, value=200):
    return np.full((h, w, 3), value, dtype=np.uint8)


def image_with_texture(w=400, h=300, patch=(300, 200, 60, 60)):
    img = flat_image(w, h)
    x, y, pw, ph = patch
    rng = np.random.default_rng(1)
    img[y : y + ph, x : x + pw] = rng.integers(0, 255, size=(ph, pw, 3), dtype=np.uint8)
    return img


AUTO = AutoRoi(mode="auto", w=60, h=60, viewport_rect=[0, 0, 400, 300], step=20)


def test_refine_finds_the_textured_window_not_the_centre():
    img = image_with_texture()
    roi, std = refine_main_roi(img, AUTO, AUTO.resolve())
    assert std > 40
    x, y, w, h = roi
    assert 280 <= x <= 320 and 180 <= y <= 220


def test_refine_on_a_flat_image_reports_near_zero_texture():
    roi, std = refine_main_roi(flat_image(), AUTO, AUTO.resolve())
    assert std == pytest.approx(0.0, abs=0.01)


def test_refine_is_a_noop_for_non_auto_specs():
    spec = CenterRoi(mode="center", w=60, h=60, viewport_rect=[0, 0, 400, 300])
    fallback = spec.resolve()
    roi, _ = refine_main_roi(image_with_texture(), spec, fallback)
    assert roi == fallback


def test_refine_falls_back_when_the_image_is_missing():
    fallback = (1, 2, 3, 4)
    assert refine_main_roi(None, AUTO, fallback) == (fallback, 0.0)


def test_refine_is_deterministic():
    img = image_with_texture()
    assert refine_main_roi(img, AUTO, AUTO.resolve()) == refine_main_roi(img, AUTO, AUTO.resolve())


def test_save_and_load_round_trip(tmp_path):
    img = image_with_texture()
    config = FakeConfig(AUTO)
    ref = save_baseline("mzk", img, config, base_dir=str(tmp_path))

    assert os.path.exists(ref.path)
    loaded = load_baseline("mzk", base_dir=str(tmp_path))
    assert loaded is not None
    assert loaded.path == ref.path
    assert loaded.roi_main == ref.roi_main
    assert loaded.config_hash == "hash1"
    assert loaded.main_std > 40


def test_save_writes_the_two_crops(tmp_path):
    save_baseline("mzk", image_with_texture(), FakeConfig(AUTO), base_dir=str(tmp_path))
    for kind in ("baseline", "test", "main"):
        path = asset_path("mzk", kind, base_dir=str(tmp_path))
        assert path and os.path.exists(path)
    main = cv2.imread(asset_path("mzk", "main", base_dir=str(tmp_path)))
    assert main.shape[:2] == (60, 60)


def test_missing_pointer_yields_no_baseline(tmp_path):
    assert load_baseline("mzk", base_dir=str(tmp_path)) is None
    assert asset_path("mzk", "baseline", base_dir=str(tmp_path)) is None


def test_pointer_referencing_a_deleted_file_yields_none(tmp_path):
    ref = save_baseline("mzk", image_with_texture(), FakeConfig(AUTO), base_dir=str(tmp_path))
    os.remove(ref.path)
    assert load_baseline("mzk", base_dir=str(tmp_path)) is None


def test_invalid_kind_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        asset_path("mzk", "../../etc/passwd", base_dir=str(tmp_path))


def test_unsafe_entity_id_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        load_baseline("../escape", base_dir=str(tmp_path))


def test_prune_keeps_only_the_newest_captures(tmp_path):
    config = FakeConfig(AUTO)
    import time

    for _ in range(7):
        save_baseline("mzk", image_with_texture(), config, base_dir=str(tmp_path))
        time.sleep(1.01)
    assert len(captures("mzk", base_dir=str(tmp_path))) <= 5


def test_is_stale_detects_config_change_and_missing():
    config = FakeConfig(AUTO)
    assert is_stale(None, config) == "missing"
    ref = BaselineRef(
        path="x.png",
        captured_at="2026-08-27T10:00:00",
        roi_test=(0, 0, 1, 1),
        roi_main=(0, 0, 1, 1),
        doc_url="",
        config_hash="different",
    )
    assert is_stale(ref, config) == "config_changed"


def test_is_stale_detects_an_old_baseline():
    config = FakeConfig(AUTO)
    ref = BaselineRef(
        path="x.png",
        captured_at="2020-01-01T00:00:00",
        roi_test=(0, 0, 1, 1),
        roi_main=(0, 0, 1, 1),
        doc_url="",
        config_hash="hash1",
    )
    assert is_stale(ref, config) == "too_old"


def test_crops_manifest_is_array_driven(tmp_path):
    save_baseline("mzk", image_with_texture(), FakeConfig(AUTO), base_dir=str(tmp_path))
    manifest = crops_manifest("mzk", base_dir=str(tmp_path))
    assert {c["kind"] for c in manifest["crops"]} == {"baseline", "test", "main"}
    assert manifest["capturedAt"]
    assert all(c["url"].startswith("/admin/entity/mzk/baseline/") for c in manifest["crops"])
    assert not any(c["url"].startswith("/api/") for c in manifest["crops"])


def test_crops_manifest_is_empty_without_a_baseline(tmp_path):
    assert crops_manifest("mzk", base_dir=str(tmp_path))["crops"] == []


def test_region_similarity_and_threshold():
    a = image_with_texture()
    b = a.copy()
    roi = (300, 200, 60, 60)
    assert region_similarity(crop(a, roi), crop(b, roi)) == 1.0
    assert is_region_similar(crop(a, roi), crop(b, roi))

    b[200:260, 300:360] = 0
    assert region_similarity(crop(a, roi), crop(b, roi)) < 0.5
    assert not is_region_similar(crop(a, roi), crop(b, roi))


def test_crop_rejects_an_out_of_bounds_roi():
    assert crop(flat_image(100, 100), (90, 90, 50, 50)) is None
    assert crop(None, (0, 0, 1, 1)) is None


def test_mismatched_shapes_are_not_similar():
    assert not is_region_similar(flat_image(10, 10), flat_image(20, 20))
    assert region_similarity(flat_image(10, 10), flat_image(20, 20)) == 0.0
