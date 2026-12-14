"""
FloodCanTho - Project Restructuring Tool.

Mac dinh: DRY RUN
Su dung --apply de thuc hien di chuyen.
"""

from pathlib import Path
from datetime import datetime
import argparse
import ast
import re
import shutil
import json

from config.paths import ROOT


GROUPS = {
    "01_data_exploration": [
        2, 3, 4, 5,
        19, 20, 21, 22, 23, 24, 42,
    ],

    "02_preprocessing": [
        6, 7, 8, 12,
        25, 26, 27, 28, 29,
    ],

    "03_training": [
        9, 10, 11, 13,
        30, 31, 39, 41,
    ],

    "04_evaluation": [
        14, 32, 33, 34, 35,
        36, 37, 38, 40,
    ],
}


ROOT_EVALUATION_FILES = [
    "evaluate_ml_grid.py",
    "evaluate_ml_balanced.py",
    "evaluate_ml_raster_v3.py",
    "analyze_ml_errors_v4.py",
    "analyze_ml_spatial_v5.py",
    "audit_ml_spatial_v6.py",
    "evaluate_ml_distance_v7_fixed.py",
    "evaluate_ml_spatial_buffer_v8.py",
]


ROOT_PATTERN = re.compile(
    r'(?m)^ROOT\s*=\s*Path\(__file__\)'
    r'\.resolve\(\)'
    r'(?:\.parents\[1\]|\.parent\.parent|\.parent)'
    r'[ \t]*$'
)


def normalize_source(source):

    updated = ROOT_PATTERN.sub(
        "from config.paths import ROOT",
        source
    )

    # Chuan hoa ROOT tuyet doi
    updated = updated.replace(
        'ROOT = Path(r"D:\\FloodCanTho")',
        'from config.paths import ROOT'
    )

    # Chuan hoa duong dan bao cao V1
    updated = updated.replace(
        'OUTPUT_DIR = Path(r"D:\\FloodCanTho\\reports\\ml_evaluation")',
        'from config.paths import REPORT_DIR\n'
        'OUTPUT_DIR = REPORT_DIR / "ml_evaluation"'
    )

    # Chuan hoa duong dan bao cao V2
    updated = updated.replace(
        'OUTPUT_DIR = Path(r"D:\\FloodCanTho\\reports\\ml_evaluation_v2")',
        'from config.paths import REPORT_DIR\n'
        'OUTPUT_DIR = REPORT_DIR / "ml_evaluation_v2"'
    )

    return updated


def build_plan():

    scripts_dir = ROOT / "scripts"
    planned = []

    for source in sorted(scripts_dir.glob("*.py")):

        match = re.match(r"^(\d+)_", source.name)

        if not match:
            continue

        number = int(match.group(1))

        for group, numbers in GROUPS.items():

            if number in numbers:

                destination = (
                    scripts_dir / group / source.name
                )

                planned.append(
                    (source, destination)
                )

                break

    for filename in ROOT_EVALUATION_FILES:

        source = ROOT / filename

        destination = (
            scripts_dir
            / "04_evaluation"
            / filename
        )

        if source.exists():
            planned.append(
                (source, destination)
            )

        elif not destination.exists():
            raise FileNotFoundError(filename)

    return planned


def validate_plan(planned):

    validated = []

    for source, destination in planned:

        if not source.is_file():
            raise FileNotFoundError(source)

        if destination.exists():
            raise FileExistsError(destination)

        original = source.read_text(
            encoding="utf-8-sig"
        )

        updated = normalize_source(original)

        # Dung lai neu chua chuan hoa duoc
        if original == updated:
            raise RuntimeError(
                f"Chua chuan hoa: {source.name}"
            )

        # Kiem tra cu phap
        compile(updated, str(destination), "exec")

        # Kiem tra duong dan tuyet doi con sot
        if "d:\\floodcantho" in updated.lower():
            raise RuntimeError(
                f"Con duong dan tuyet doi: {source.name}"
            )

        validated.append(
            (source, destination, updated)
        )

        print(f"[READY] {source.name}")
        print(
            f"        -> {destination.relative_to(ROOT)}"
        )

    return validated


def apply_plan(validated):

    stamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    backup_dir = (
        ROOT
        / "backups"
        / f"restructure_{stamp}"
    )

    backup_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    records = []

    # Sao luu toan bo file truoc khi thay doi
    for source, destination, updated in validated:

        backup_file = (
            backup_dir
            / source.relative_to(ROOT)
        )

        backup_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(source, backup_file)

        records.append({
            "source": str(source.relative_to(ROOT)),
            "destination": str(
                destination.relative_to(ROOT)
            ),
        })

    manifest = backup_dir / "manifest.json"

    manifest.write_text(
        json.dumps(
            records,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    created = []

    try:

        # Tao file moi truoc khi xoa file cu
        for source, destination, updated in validated:

            destination.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with destination.open(
                "x",
                encoding="utf-8"
            ) as file:

                created.append(destination)

                file.write(updated)

            compile(
                destination.read_text(
                    encoding="utf-8"
                ),
                str(destination),
                "exec"
            )

        # Chi xoa file cu sau khi tao thanh cong
        for source, destination, updated in validated:

            source.unlink()

            print(
                f"[MOVED] {source.name}"
            )

    except Exception:

        print("\n[ERROR] Dang khoi phuc file...")

        for source, destination, updated in validated:

            backup_file = (
                backup_dir
                / source.relative_to(ROOT)
            )

            if not source.exists():
                shutil.copy2(
                    backup_file,
                    source
                )

        for destination in created:
            if destination.exists():
                destination.unlink()

        raise

    print("\n===== HOAN THANH =====")
    print("So file da di chuyen:", len(records))
    print("Ban sao luu:", backup_dir)
    print("Manifest:", manifest)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    print("=" * 60)
    print("FLOODCANTHO - RESTRUCTURE PROJECT")
    print("=" * 60)

    planned = build_plan()

    if not planned:
        print("Khong co file can di chuyen.")
        return

    validated = validate_plan(planned)

    print("\nTong so file:", len(validated))

    if not args.apply:

        print("DRY RUN HOAN THANH")
        print("CHUA THAY DOI BAT KY FILE NAO")

        return

    apply_plan(validated)


if __name__ == "__main__":
    main()