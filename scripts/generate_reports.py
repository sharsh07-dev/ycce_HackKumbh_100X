"""CLI wrapper to generate district & station PDF/CSV reports."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import session_scope
from app.services.reporting.reports import export_stations_csv, generate_district_pdf_report

if __name__ == "__main__":
    out_dir = PROJECT_ROOT / "data" / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    with session_scope() as db:
        (out_dir / "nagpur_district_brief.pdf").write_bytes(generate_district_pdf_report(db, district="Nagpur"))
        (out_dir / "aquasentinel_stations.csv").write_text(export_stations_csv(db), encoding="utf-8")
    print("Exported reports to", out_dir)
