"""CLI wrapper to train all multi-horizon models."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.training.train_pipeline import train_and_evaluate_all_horizons

if __name__ == "__main__":
    train_and_evaluate_all_horizons(
        PROJECT_ROOT / "data" / "processed" / "nagpur_10yr_daily.csv",
        PROJECT_ROOT / "models",
        PROJECT_ROOT / "data" / "processed" / "forecast_metrics.csv",
    )
