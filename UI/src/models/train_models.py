import pandas as pd
import numpy as np
import logging
import joblib
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit, GridSearchCV
from sklearn.metrics import classification_report, accuracy_score, f1_score, recall_score
from imblearn.over_sampling import SMOTE
from sklearn.preprocessing import LabelEncoder
import shap
import matplotlib.pyplot as plt

# -----------------------------
# Configuration & Logging
# -----------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

DATA_PATH = Path("data/Drought_Prediction.csv")
MODEL_DIR = Path("src/models")
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# -----------------------------
# Utility Functions
# -----------------------------
def load_and_prepare_data(file_path):
    """Loads dataset and prepares temporal features."""
    logging.info(f"Loading data from {file_path}")
    df = pd.read_csv(file_path)
    
    if 'year' in df.columns and 'month' in df.columns:
        df['date'] = pd.to_datetime(df[['year', 'month']].assign(day=1))
    
    df = df.sort_values(by=["district", "date"]).reset_index(drop=True)
    
    # Feature selection
    features = [
        "rainfall_mm", "SoilMoi_0_10", "SoilMoi_10_40", "SoilMoi_40_100", 
        "SoilMoi_100_200", "et_mean_mm", "ndvi", "mean_temp_c", "ndvi_anomaly",
        "rainfall_roll3", "rainfall_roll6", "month_sin", "month_cos"
    ]
    
    # Keep only available features
    features = [f for f in features if f in df.columns]
    target = 'future_drought_class'
    
    df = df.dropna(subset=features + [target])
    return df, features, target

def build_xgb_model(X_train, y_train):
    """Trains XGBoost model with TimeSeries cross-validation and Hyperparameter tuning."""
    logging.info("Training XGBoost Classifier with GridSearchCV...")
    
    # Handling Class Imbalance with SMOTE
    smote = SMOTE(random_state=42)
    X_res, y_res = smote.fit_resample(X_train, y_train)
    logging.info(f"After SMOTE: {X_res.shape[0]} samples.")

    # Base Model
    xgb_model = xgb.XGBClassifier(
        objective='multi:softprob',
        random_state=42,
        eval_metric='mlogloss',
        use_label_encoder=False
    )
    
    # Grid Search Params
    param_grid = {
        'n_estimators': [100, 200],
        'max_depth': [4, 6],
        'learning_rate': [0.05, 0.1],
        'subsample': [0.8, 1.0]
    }
    
    # Time Series Split
    tscv = TimeSeriesSplit(n_splits=3)
    
    grid_search = GridSearchCV(
        estimator=xgb_model,
        param_grid=param_grid,
        cv=tscv,
        scoring='f1_macro',
        n_jobs=-1,
        verbose=1
    )
    
    grid_search.fit(X_res, y_res)
    logging.info(f"Best parameters: {grid_search.best_params_}")
    
    return grid_search.best_estimator_

# -----------------------------
# Main Execution
# -----------------------------
def main():
    if not DATA_PATH.exists():
        logging.error(f"Dataset not found at {DATA_PATH}")
        return
        
    df, feature_cols, target_col = load_and_prepare_data(DATA_PATH)
    
    # Encode target
    le = LabelEncoder()
    df['target_encoded'] = le.fit_transform(df[target_col])
    
    # Time-based splitting
    train_size = int(len(df) * 0.8)
    train_df = df.iloc[:train_size]
    test_df = df.iloc[train_size:]
    
    X_train = train_df[feature_cols]
    y_train = train_df['target_encoded']
    X_test = test_df[feature_cols]
    y_test = test_df['target_encoded']
    
    logging.info(f"Train size: {len(X_train)} | Test size: {len(X_test)}")
    
    # Train
    best_xgb = build_xgb_model(X_train, y_train)
    
    # Evaluate
    logging.info("Evaluating optimal model...")
    y_pred = best_xgb.predict(X_test)
    
    acc = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred, average='macro')
    recall = recall_score(y_test, y_pred, average='macro')
    
    logging.info(f"Accuracy: {acc:.4f}")
    logging.info(f"Recall: {recall:.4f}")
    logging.info(f"F1-Score: {f1:.4f}")
    logging.info("\n" + classification_report(y_test, y_pred, target_names=le.classes_))
    
    # Save Model
    model_file = MODEL_DIR / "optimal_xgboost.pkl"
    joblib.dump(best_xgb, model_file)
    logging.info(f"Model saved to {model_file}")
    
    # Generate SHAP values for Explainability
    logging.info("Generating SHAP feature importance...")
    explainer = shap.TreeExplainer(best_xgb)
    shap_values = explainer.shap_values(X_test)
    
    plt.figure(figsize=(10, 6))
    shap.summary_plot(shap_values, X_test, plot_type="bar", show=False, class_names=le.classes_)
    plt.tight_layout()
    plt.savefig("dashboard/shap_feature_importance.png", dpi=300)
    logging.info("SHAP visualization saved to dashboard/shap_feature_importance.png")

if __name__ == "__main__":
    main()
