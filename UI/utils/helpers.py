import os
import joblib

def ensure_dir(directory):
    if not os.path.exists(directory):
        os.makedirs(directory)

def load_model(model_path):
    if os.path.exists(model_path):
        return joblib.load(model_path)
    raise FileNotFoundError(f"Model file not found: {model_path}")

def save_model(model, model_path):
    ensure_dir(os.path.dirname(model_path))
    joblib.dump(model, model_path)
