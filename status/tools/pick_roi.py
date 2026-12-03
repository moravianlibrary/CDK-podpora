import argparse
import itertools
import os
import sys

import cv2
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import settings
from app.baselines import refine_main_roi, save_baseline
from app.library_registry import LibraryRegistry, StaticFileSource
from app.visual import (
    capture_baseline,
    close_browser,
    crop,
    launch_browser,
    measure_once,
    region_similarity,
)

SIMILARITY_FLOOR = 0.95


def _registry() -> LibraryRegistry:
    registry = LibraryRegistry(StaticFileSource(settings.LIBRARIES_CONFIG_PATH))
    registry.load()
    return registry


def _targets(registry, ids):
    libs = registry.libraries()
    if ids:
        wanted = set(ids)
        libs = [lib for lib in libs if lib.id in wanted]
    return libs


def cmd_shoot(args):
    registry = _registry()
    targets = _targets(registry, args.lib)
    os.makedirs(args.out, exist_ok=True)

    with sync_playwright() as playwright:
        browser, context, page = launch_browser(playwright)
        try:
            for lib in targets:
                image = capture_baseline(page, lib.doc_url, args.settle)
                if image is None:
                    print(f"{lib.id:6s} FAILED to capture")
                    continue
                path = os.path.join(args.out, f"{lib.id}.png")
                cv2.imwrite(path, image)
                roi, std = refine_main_roi(image, lib.roi_main_spec, lib.roi_main)
                flag = "" if std >= getattr(lib.roi_main_spec, "min_std", 15.0) else "  <-- TOO FLAT"
                print(f"{lib.id:6s} saved {path}  main_roi={roi} std={std}{flag}")
                if args.save_baseline:
                    ref = save_baseline(lib.id, image, lib)
                    print(f"       baseline stored at {ref.path}")
        finally:
            close_browser(None, browser, context, page)


def cmd_validate(args):
    registry = _registry()
    libs = registry.libraries()
    images = {}
    for lib in libs:
        path = os.path.join(args.out, f"{lib.id}.png")
        image = cv2.imread(path) if os.path.exists(path) else None
        if image is None:
            print(f"missing screenshot for {lib.id}: run 'shoot' first ({path})")
            return 1
        images[lib.id] = image

    print("TEST crop pairwise similarity (must be uniform >= %.2f):" % SIMILARITY_FLOOR)
    worst = 1.0
    for a, b in itertools.combinations(images, 2):
        lib_a = registry.require(a)
        score = region_similarity(crop(images[a], lib_a.roi_test), crop(images[b], lib_a.roi_test))
        worst = min(worst, score)
        mark = "ok" if score >= SIMILARITY_FLOOR else "MISMATCH"
        print(f"  {a:6s} vs {b:6s}  {score:.4f}  {mark}")

    print(f"\nworst pair: {worst:.4f}")
    if worst < SIMILARITY_FLOOR:
        print("The TEST rectangle contains library-specific content. Move it off the")
        print("document title / breadcrumb / source panel, or set a per-library roi.test override.")

    print("\nMAIN crop texture (flat crops match instantly and break the render metric):")
    ok = True
    for lib in libs:
        roi, std = refine_main_roi(images[lib.id], lib.roi_main_spec, lib.roi_main)
        floor = getattr(lib.roi_main_spec, "min_std", 15.0)
        good = std >= floor
        ok = ok and good
        print(f"  {lib.id:6s} roi={roi} std={std:6.2f} {'ok' if good else 'TOO FLAT'}")

    return 0 if (worst >= SIMILARITY_FLOOR and ok) else 1


def cmd_measure(args):
    registry = _registry()
    lib = registry.require(args.lib)
    with sync_playwright() as playwright:
        browser, context, page = launch_browser(playwright)
        try:
            image = capture_baseline(page, lib.doc_url, args.settle)
            ref = save_baseline(lib.id, image, lib)
            print(f"baseline {ref.path}\n  roi_test={ref.roi_test} roi_main={ref.roi_main} "
                  f"main_std={ref.main_std}")
            for i in range(args.repeat):
                result = measure_once(
                    page, lib.doc_url, image, ref.roi_test, ref.roi_main, lib.thresholds
                )
                print(f"  run {i + 1}: T1={result.t1}s T2={result.t2}s "
                      f"status={result.status} outcome={result.outcome}"
                      + (f" error={result.error}" if result.error else ""))
        finally:
            close_browser(None, browser, context, page)


def main():
    parser = argparse.ArgumentParser(
        description="Capture baselines and validate ROI geometry against the live portal."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    shoot = sub.add_parser("shoot", help="screenshot each library's sample document")
    shoot.add_argument("--lib", action="append")
    shoot.add_argument("--out", default="roi_shots")
    shoot.add_argument("--settle", type=float, default=settings.BASELINE_SETTLE_SEC)
    shoot.add_argument("--save-baseline", action="store_true")
    shoot.set_defaults(func=cmd_shoot)

    validate = sub.add_parser("validate", help="check the shared TEST geometry assumption")
    validate.add_argument("--out", default="roi_shots")
    validate.set_defaults(func=cmd_validate)

    measure = sub.add_parser("measure", help="one-shot baseline + render measurement")
    measure.add_argument("--lib", required=True)
    measure.add_argument("--repeat", type=int, default=2)
    measure.add_argument("--settle", type=float, default=settings.BASELINE_SETTLE_SEC)
    measure.set_defaults(func=cmd_measure)

    args = parser.parse_args()
    raise SystemExit(args.func(args) or 0)


if __name__ == "__main__":
    main()
