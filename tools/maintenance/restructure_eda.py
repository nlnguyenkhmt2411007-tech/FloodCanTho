"""
FloodCanTho - Restructure EDA TIFF.

Mac dinh: DRY RUN.
Them --apply de thuc hien thay doi.
"""

from datetime import datetime
import argparse
import shutil

from config.paths import ROOT


SOURCE = ROOT / "eda_tiff"

DESTINATION = (
    ROOT / "scripts" / "06_tiff_experiments"
)

CONFIG_FILE = ROOT / "config" / "paths.py"


def normalize_source(content):

    content = content.replace(
        'ROOT = Path(r"D:\\FloodCanTho")',
        'from config.paths import ROOT'
    )

    content = content.replace(
        'DATA_DIR = Path(r"D:\\FloodCanTho\\data\\raw")',
        'from config.paths import RAW_DATA_DIR as DATA_DIR'
    )

    return content


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    files = sorted(SOURCE.glob("*.py"))

    if len(files) != 10:
        raise RuntimeError(
            f"Can 10 file Python, tim thay {len(files)}"
        )

    if DESTINATION.exists():
        raise FileExistsError(DESTINATION)

    planned = []

    print("=" * 60)
    print("FLOODCANTHO - RESTRUCTURE EDA TIFF")
    print("=" * 60)

    # 01. Kiem tra tung file
    for file in files:

        original = file.read_text(
            encoding="utf-8-sig"
        )

        updated = normalize_source(original)

        if original == updated:
            raise RuntimeError(
                f"Chua chuan hoa: {file.name}"
            )

        if "d:\\floodcantho" in updated.lower():
            raise RuntimeError(
                f"Con duong dan tuyet doi: {file.name}"
            )

        compile(updated, str(file), "exec")

        planned.append((file, updated))

        print(f"[READY] {file.name}")

    # 02. Cap nhat config
    config_original = CONFIG_FILE.read_text(
        encoding="utf-8-sig"
    )

    old_line = 'EDA_DIR = ROOT / "eda_tiff"'

    new_line = (
        'EDA_DIR = SCRIPTS_DIR / "06_tiff_experiments"'
    )

    if config_original.count(old_line) != 1:
        raise RuntimeError(
            "Khong tim thay dung khai bao EDA_DIR"
        )

    config_updated = config_original.replace(
        old_line,
        new_line
    )

    compile(
        config_updated,
        str(CONFIG_FILE),
        "exec"
    )

    print("[READY] config/paths.py")

    print("\nTong so script:", len(planned))

    # 03. Che do xem truoc
    if not args.apply:

        print("\nDRY RUN HOAN THANH")
        print("CHUA THAY DOI MA NGUON")

        return

    # 04. Sao luu truoc khi thay doi
    stamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    backup = (
        ROOT / "backups" / f"eda_restructure_{stamp}"
    )

    backup.mkdir(parents=True, exist_ok=False)

    shutil.copytree(
        SOURCE,
        backup / "eda_tiff"
    )

    shutil.copy2(
        CONFIG_FILE,
        backup / "paths.py"
    )

    # 05. Tao file moi
    created = False

    try:

        DESTINATION.mkdir(exist_ok=False)
        created = True

        for file, updated in planned:

            target = DESTINATION / file.name

            target.write_text(
                updated,
                encoding="utf-8"
            )

            compile(
                target.read_text(encoding="utf-8"),
                str(target),
                "exec"
            )

            print(f"[CREATED] {target.name}")

        # 06. Cap nhat cau hinh
        CONFIG_FILE.write_text(
            config_updated,
            encoding="utf-8"
        )

        # 07. Xoa cac file cu da sao luu
        for file, _ in planned:
            file.unlink()

        # Chi xoa thu muc neu thuc su rong
        if not any(SOURCE.iterdir()):
            SOURCE.rmdir()

    except Exception:

        SOURCE.mkdir(exist_ok=True)

        for file, _ in planned:

            if not file.exists():

                shutil.copy2(
                    backup / "eda_tiff" / file.name,
                    file
                )

        shutil.copy2(
            backup / "paths.py",
            CONFIG_FILE
        )

        if created:
            shutil.rmtree(DESTINATION)

        raise

    print("\n===== HOAN THANH =====")
    print("So script da di chuyen:", len(planned))
    print("Thu muc moi:", DESTINATION)
    print("Ban sao luu:", backup)


if __name__ == "__main__":
    main()