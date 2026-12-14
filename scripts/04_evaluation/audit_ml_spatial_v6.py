from pathlib import Path
import json
import pandas as pd

from config.paths import ROOT
DATA = ROOT / "data" / "processed"
BLOCK_SIZE = 200

split_path = DATA / "spatial_block_split.csv"
split = pd.read_csv(split_path)

required_split = {"block_row", "block_col", "dataset"}
if not required_split.issubset(split.columns):
    raise ValueError("File spatial_block_split.csv thieu cot.")

if split.duplicated(["block_row", "block_col"]).any():
    raise ValueError("Co khoi khong gian bi gan nhieu lan!")

allowed = {"train", "validation", "test"}
if not set(split["dataset"]).issubset(allowed):
    raise ValueError("Co nhan dataset khong hop le.")

block_lookup = {
    (int(r.block_row), int(r.block_col)): str(r.dataset)
    for r in split.itertuples(index=False)
}

locations = {}
results = {}

for name in ["train", "validation", "test"]:
    path = DATA / f"{name}_locations_v2.csv"
    df = pd.read_csv(path)

    if not {"row", "col"}.issubset(df.columns):
        raise ValueError(f"{path.name} thieu cot row/col.")

    if df[["row", "col"]].isna().any().any():
        raise ValueError(f"{path.name} co toa do rong.")

    rows = df["row"].astype(int)
    cols = df["col"].astype(int)

    if (
        (rows < 0).any() or (cols < 0).any()
        or (rows != df["row"]).any()
        or (cols != df["col"]).any()
    ):
        raise ValueError(f"{path.name} co chi so pixel khong hop le.")

    actual_blocks = list(zip(
        rows // BLOCK_SIZE,
        cols // BLOCK_SIZE
    ))

    wrong = sum(
        block_lookup.get(block) != name
        for block in actual_blocks
    )

    duplicates = int(df.duplicated(["row", "col"]).sum())

    locations[name] = set(zip(rows, cols))
    results[name] = {
        "locations": len(df),
        "unique_locations": len(locations[name]),
        "wrong_split_locations": wrong,
        "duplicate_locations": duplicates,
        "used_blocks": len(set(actual_blocks))
    }

overlap = {}
names = ["train", "validation", "test"]

for i in range(len(names)):
    for j in range(i + 1, len(names)):
        a, b = names[i], names[j]
        overlap[f"{a}_vs_{b}"] = len(
            locations[a] & locations[b]
        )

train_blocks = {
    block for block, dataset in block_lookup.items()
    if dataset == "train"
}
test_blocks = {
    block for block, dataset in block_lookup.items()
    if dataset == "test"
}

# Hai khoi duoc xem la ke nhau neu chung canh
# hoac chung goc (8 huong).
adjacent_test_blocks = sum(
    any(
        (r + dr, c + dc) in train_blocks
        for dr in [-1, 0, 1]
        for dc in [-1, 0, 1]
        if (dr, dc) != (0, 0)
    )
    for r, c in test_blocks
)

report = {
    "block_size_pixels": BLOCK_SIZE,
    "datasets": results,
    "overlapping_pixel_locations": overlap,
    "test_blocks_total": len(test_blocks),
    "test_blocks_adjacent_to_train": adjacent_test_blocks,
    "note": (
        "Block adjacency is not a measured distance in meters. "
        "This checks spatial split consistency, not independent "
        "real-world flood forecasting performance."
    )
}

print("\n===== ML V6: KIEM TRA KHONG GIAN =====")
print(json.dumps(report, indent=2, ensure_ascii=False))

problems = (
    any(v["wrong_split_locations"] for v in results.values())
    or any(v["duplicate_locations"] for v in results.values())
    or any(overlap.values())
)

print("\nKET LUAN:")
if problems:
    print("CAN KIEM TRA: Phat hien sai lech trong chia du lieu.")
else:
    print("DAT: Khong phat hien trung pixel hoac sai khoi.")
    print("LUU Y: Van can danh gia khoang cach va kha nang ro ri khong gian.")

output = ROOT / "reports" / "ml_evaluation_v6"
output.mkdir(parents=True, exist_ok=True)
report_file = output / "spatial_split_audit.json"
report_file.write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print("\nDA LUU:", report_file)
