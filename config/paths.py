"""
FloodCanTho - Quan ly duong dan dung chung cua du an.
"""

from pathlib import Path


# 01. Thu muc goc cua du an
ROOT = Path(__file__).resolve().parents[1]


# 02. Thu muc ma nguon
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"
SCRIPTS_DIR = ROOT / "scripts"
TOOLS_DIR = ROOT / "tools"


# 03. Thu muc du lieu
DATA_DIR = ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"

# Community flood reporting
COMMUNITY_DIR = DATA_DIR / "community"
COMMUNITY_UPLOADS_DIR = COMMUNITY_DIR / "uploads"
COMMUNITY_DB_PATH = COMMUNITY_DIR / "flood_reports.db"



# 04. Thu muc Machine Learning
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"


# 05. Thu muc nghien cuu TIFF
EDA_DIR = SCRIPTS_DIR / "06_tiff_experiments"
TIFF_RESULTS_DIR = ROOT / "results_tiff"


# 06. Thu muc ho tro
BACKUP_DIR = ROOT / "backups"
CACHE_DIR = ROOT / "cache"


# 07. Kiem tra duong dan
if __name__ == "__main__":
    paths = {
        "ROOT": ROOT,
        "BACKEND": BACKEND_DIR,
        "FRONTEND": FRONTEND_DIR,
        "SCRIPTS": SCRIPTS_DIR,
        "TOOLS": TOOLS_DIR,
        "DATA": DATA_DIR,
        "RAW DATA": RAW_DATA_DIR,
        "PROCESSED DATA": PROCESSED_DATA_DIR,
        "MODELS": MODEL_DIR,
        "REPORTS": REPORT_DIR,
        "EDA TIFF": EDA_DIR,
        "TIFF RESULTS": TIFF_RESULTS_DIR,
        "BACKUPS": BACKUP_DIR,
        "CACHE": CACHE_DIR,
    }

    print("===== FLOODCANTHO PROJECT PATHS =====")

    for name, path in paths.items():
        status = "OK" if path.exists() else "MISSING"
        print(f"[{status}] {name}: {path}")