
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

# ============================================================
# 1. CAU HINH DU AN FLOODCANTHO
# ============================================================

from config.paths import ROOT

INPUT_DIR = ROOT / "data" / "raw"
OUTPUT_DIR = ROOT / "results_tiff" / "cleaned"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FILES = [
    "2years.tif",
    "5years.tif",
    "10years.tif",
    "20years.tif",
    "50years.tif",
    "100years.tif",
    "2011inundationMap.tif",
]

NODATA_OUTPUT = -9999.0

# "flag": giu nguyen gia tri am va thong ke
# "nodata": chuyen gia tri am thanh NoData
NEGATIVE_POLICY = "flag"

report = []

print("=" * 65)
print("LAM SACH DU LIEU RASTER TIFF - FLOODCANTHO")
print("=" * 65)

# ============================================================
# 2. DOC VA KIEM TRA DU LIEU TIFF
# ============================================================

for filename in FILES:

    input_path = INPUT_DIR / filename

    if not input_path.exists():
        print(f"\nKHONG TIM THAY: {input_path}")
        continue

    print(f"\nDang lam sach: {filename}")

    with rasterio.open(input_path) as src:

        raw = src.read(1)

        # Doc mask cua raster goc
        source_valid = src.read_masks(1) > 0

        # Kiem tra gia tri huu han
        finite_mask = np.isfinite(raw)

        # Pixel hop le phai thoa man ca hai dieu kien
        valid_mask = source_valid & finite_mask

        # ====================================================
        # 3. THONG KE CHAT LUONG DU LIEU GOC
        # ====================================================

        total_pixels = int(raw.size)

        nodata_count = int(
            np.count_nonzero(~source_valid)
        )

        nan_count = int(
            np.count_nonzero(np.isnan(raw))
        )

        inf_count = int(
            np.count_nonzero(np.isinf(raw))
        )

        negative_mask = valid_mask & (raw < 0)

        negative_count = int(
            np.count_nonzero(negative_mask)
        )

        zero_count = int(
            np.count_nonzero(valid_mask & (raw == 0))
        )

        positive_count = int(
            np.count_nonzero(valid_mask & (raw > 0))
        )

        valid_before = int(
            np.count_nonzero(valid_mask)
        )

        # ====================================================
        # 4. LAM SACH GIA TRI PIXEL
        # ====================================================

        # Tao ban sao, khong thay doi raster goc
        cleaned = raw.astype(
            np.float32,
            copy=True
        )

        # Chuan hoa NoData, NaN va Inf
        cleaned[~valid_mask] = NODATA_OUTPUT

        # Xu ly gia tri am theo chinh sach
        if NEGATIVE_POLICY == "flag":

            # Chi ghi nhan, khong xoa gia tri am
            pass

        elif NEGATIVE_POLICY == "nodata":

            cleaned[negative_mask] = NODATA_OUTPUT

        else:

            raise ValueError(
                "NEGATIVE_POLICY phai la flag hoac nodata"
            )

        # Mask hop le sau khi lam sach
        clean_valid = (
            np.isfinite(cleaned)
            & (cleaned != NODATA_OUTPUT)
        )

        values = cleaned[clean_valid]

        valid_after = int(
            np.count_nonzero(clean_valid)
        )

        # ====================================================
        # 5. CAU HINH GHI GEOTIFF
        # ====================================================

        profile = src.profile.copy()

        # Loai bo kich thuoc block cu cua TIFF goc
        # De tranh loi RasterBlockError
        profile.pop("blockxsize", None)
        profile.pop("blockysize", None)

        # Cau hinh TIFF moi
        profile.update(
            driver="GTiff",
            dtype="float32",
            count=1,
            nodata=NODATA_OUTPUT,
            compress="deflate",
            predictor=3,
            tiled=True,
            blockxsize=256,
            blockysize=256,
            BIGTIFF="IF_SAFER",
        )

        output_path = OUTPUT_DIR / filename

        # ====================================================
        # 6. GHI FILE TIFF DA LAM SACH
        # ====================================================

        with rasterio.open(
            output_path,
            "w",
            **profile
        ) as dst:

            dst.write(cleaned, 1)

        # ====================================================
        # 7. KIEM TRA LAI FILE SAU KHI GHI
        # ====================================================

        with rasterio.open(output_path) as check:

            same_shape = (
                check.width == src.width
                and check.height == src.height
            )

            same_crs = check.crs == src.crs

            same_transform = (
                check.transform == src.transform
            )

            same_nodata = (
                check.nodata == NODATA_OUTPUT
            )

            verified = (
                same_shape
                and same_crs
                and same_transform
                and same_nodata
            )

            if not verified:
                raise RuntimeError(
                    f"Kiem tra metadata that bai: {filename}"
                )

            # Kiem tra so pixel hop le
            output_mask = check.read_masks(1) > 0

            output_valid_count = int(
                np.count_nonzero(output_mask)
            )

            if output_valid_count != valid_after:
                raise RuntimeError(
                    f"So pixel hop le khong khop: {filename}"
                )

        # ====================================================
        # 8. TAO BAO CAO CHAT LUONG DU LIEU
        # ====================================================

        report.append({
            "file": filename,
            "width": src.width,
            "height": src.height,
            "crs": str(src.crs),
            "resolution_x": src.res[0],
            "resolution_y": src.res[1],
            "total_pixels": total_pixels,
            "nodata_pixels": nodata_count,
            "nan_pixels": nan_count,
            "inf_pixels": inf_count,
            "negative_pixels": negative_count,
            "zero_pixels": zero_count,
            "positive_pixels": positive_count,
            "valid_pixels_before_cleaning": valid_before,
            "valid_pixels_after_cleaning": valid_after,
            "invalid_pixels_after_cleaning": (
                total_pixels - valid_after
            ),
            "min_after_cleaning": (
                float(values.min())
                if len(values) else np.nan
            ),
            "max_after_cleaning": (
                float(values.max())
                if len(values) else np.nan
            ),
            "mean_after_cleaning": (
                float(values.mean())
                if len(values) else np.nan
            ),
            "negative_policy": NEGATIVE_POLICY,
            "metadata_verified": verified,
        })

        print(f"  Tong pixel          : {total_pixels:,}")
        print(f"  NoData goc          : {nodata_count:,}")
        print(f"  NaN                 : {nan_count:,}")
        print(f"  Inf                 : {inf_count:,}")
        print(f"  Gia tri am          : {negative_count:,}")
        print(f"  Gia tri bang 0      : {zero_count:,}")
        print(f"  Gia tri duong       : {positive_count:,}")
        print(f"  Pixel hop le truoc  : {valid_before:,}")
        print(f"  Pixel hop le sau    : {valid_after:,}")
        print(f"  Metadata verified   : {verified}")
        print(f"  Da luu              : {output_path}")

# ============================================================
# 9. XUAT BAO CAO CSV
# ============================================================

if not report:
    raise RuntimeError(
        "Khong co file TIFF nao duoc xu ly."
    )

df = pd.DataFrame(report)

csv_path = OUTPUT_DIR / "data_cleaning_report.csv"

df.to_csv(
    csv_path,
    index=False,
    encoding="utf-8-sig"
)

# ============================================================
# 10. HIEN THI TONG KET
# ============================================================

print("\n" + "=" * 65)
print("HOAN THANH LAM SACH DU LIEU TIFF")
print("=" * 65)

columns = [
    "file",
    "nodata_pixels",
    "nan_pixels",
    "inf_pixels",
    "negative_pixels",
    "valid_pixels_before_cleaning",
    "valid_pixels_after_cleaning",
    "metadata_verified",
]

print(df[columns].to_string(index=False))

print("\nTong so file da xu ly:", len(df))
print("Bao cao CSV:", csv_path)
print("Thu muc TIFF sach:", OUTPUT_DIR)

print("\nDU LIEU TIFF GOC KHONG BI THAY DOI.")
