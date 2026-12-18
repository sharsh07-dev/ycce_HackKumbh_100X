from pathlib import Path
import logging

# Directory Settings
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SRC_DIR = BASE_DIR / "src"
MODELS_DIR = SRC_DIR / "models"
DASHBOARD_DIR = BASE_DIR / "dashboard"

# Feature configurations
CATEGORICAL_FEATURES = ["district"]
NUMERICAL_FEATURES = [
    "rainfall_mm", "SoilMoi_0_10", "SoilMoi_10_40", "SoilMoi_40_100", 
    "SoilMoi_100_200", "et_mean_mm", "ndvi", "mean_temp_c", "ndvi_anomaly",
    "rainfall_roll3", "rainfall_roll6", "month_sin", "month_cos"
]
TARGET_COL = "future_drought_class"
EXPECTED_CLASSES = ["No Drought", "Moderate", "Severe", "Extreme"]

# Model Hyperparameters
SEED = 42

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(module)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
