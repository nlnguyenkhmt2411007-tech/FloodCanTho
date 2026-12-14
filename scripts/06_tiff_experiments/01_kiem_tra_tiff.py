
from pathlib import Path

import numpy as np
import rasterio

from config.paths import RAW_DATA_DIR as DATA_DIR

TIFF_FILES = [
    "2years.tif",
    "5years.tif",
    "10years.tif",
    "20years.tif",
    "50years.tif",
    "100years.tif",
    "2011inundationMap.tif",
]

print("=" * 65)
print("KHAM PHA CAU TRUC DU LIEU TIFF - FLOODCANTHO")
print("=" * 65)

for filename in TIFF_FILES:
    path = DATA_DIR / filename

    if not path.exists():
        print(f"\nKHONG TIM THAY: {path}")
        continue

    with rasterio.open(path) as src:
        raster = src.read(1, masked=True)
        values = raster.compressed()
        values = values[np.isfinite(values)]

        print(f"\nFILE: {filename}")
        print(f"  Kich thuoc       : {src.width} x {src.height}")
        print(f"  So band          : {src.count}")
        print(f"  Kieu du lieu     : {src.dtypes[0]}")
        print(f"  He toa do        : {src.crs}")
        print(f"  Do phan giai     : {src.res}")
        print(f"  NoData           : {src.nodata}")
        print(f"  Pixel hop le     : {len(values):,}")

        if len(values) > 0:
            print(f"  Gia tri nho nhat : {values.min():.6f}")
            print(f"  Gia tri lon nhat : {values.max():.6f}")
            print(f"  Trung binh       : {values.mean():.6f}")
            print(f"  Pixel > 0.1      : {(values > 0.1).sum():,}")
            print(f"  Pixel > 0.5      : {(values > 0.5).sum():,}")

print("\nHOAN THANH KIEM TRA 7 FILE TIFF")
