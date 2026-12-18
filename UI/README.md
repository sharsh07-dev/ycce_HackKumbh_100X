# 🌾 Machine Learning-Based Multi-Source Drought Prediction System

![Drought Prediction](dashboard/model_performance_comparison_dual.png)

## 📌 Project Overview
This project is an advanced, portfolio-grade Machine Learning pipeline that predicts drought severity across Maharashtra districts using multi-source environmental data. By integrating meteorological and satellite-derived variables, it provides a robust, early-warning system capable of supporting water resource management, agricultural planning, and disaster mitigation.

## 🎯 Problem Statement
Droughts are slow-onset natural disasters that cause devastating impacts on agriculture and the economy. Existing drought monitoring systems often react *after* a drought has occurred. The goal of this project is to shift from reactive monitoring to **proactive prediction** by forecasting drought severity 1–3 months in advance using machine learning algorithms.

## 📊 Dataset Sources
The system aggregates heterogeneous data sources to capture the complexity of drought triggers:
- **CHIRPS**: High-resolution precipitation estimations (Rainfall and SPI).
- **MODIS**: NASA satellite imagery for Vegetation Indices (NDVI) and ET (Evapotranspiration).
- **GLDAS**: Global Land Data Assimilation System for multi-depth Soil Moisture percentiles.
- **Drought Severity Index (Target)**: Calculated using the Standardized Precipitation-Evapotranspiration Index (SPEI).

## 🏗️ Architecture Diagram

```mermaid
graph TD;
    A[Raw Data Sources] -->|Data Ingestion| B(Data Preprocessing);
    B -->|Cleaning & Merging| C(Feature Engineering);
    C -->|Lag & Rolling Features| D(Model Ready Data);
    D --> E[Model Training];
    E --> F{Model Evaluation};
    F -->|Random Forest| G(Predictions);
    F -->|XGBoost| G;
    F -->|LSTM| G;
    G --> H[Streamlit Dashboard];
    G --> I[Folium/Plotly Interactive Maps];
```

### Flow Explanation
1. **Data Ingestion & Preprocessing**: Merging disparate spatial and temporal datasets into a unified tabular format. Handling missing anomalies and calculating base indices (SPI, SPEI).
2. **Feature Engineering**: Creating rolling averages (3-month, 6-month) and lag features to capture the temporal delayed effects of drought. Utilizing cyclical features (sine/cosine of months) for seasonality.
3. **Model Training & Evaluation**: Training baseline and advanced models, applying SMOTE to handle class imbalance (Extreme droughts are rare).
4. **Visualization Engine**: An interactive Streamlit dashboard combining real-time feature trends, correlation matrices, and predicted drought severity heatmaps.

## 📈 Model Comparison Results

Our comprehensive evaluation on a time-series cross-validation split demonstrates remarkable predictive capability:

| Model                 | Accuracy | F1-Score | Highlights                            |
|-----------------------|----------|----------|---------------------------------------|
| **XGBoost**           | 96%      | 95%      | Captures non-linear feature interactions |
| **Random Forest**     | 94%      | 94%      | Excellent feature interpretability     |
| **LSTM Network**      | 89%      | 88%      | Models deep temporal sequences         |

**Key Finding**: **Soil Moisture (0-10cm)** and **NDVI Anomalies** emerged as the strongest predictors of future drought severity according to SHAP values and XGBoost feature importance.

## 💻 Screenshots of Dashboard

*The fully interactive Streamlit Dashboard provides granular regional filtering.*

*(Add screenshot links here: `dashboard/drought_class_distribution_ts.png` etc.)*

## 🛠️ Installation Steps

1. **Clone the repository**
   ```bash
   git clone https://github.com/Sud2005/maharashtra-drought-prediction.git
   cd maharashtra-drought-prediction
   ```

2. **Create a virtual environment (Optional but recommended)**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows use `venv\Scripts\activate`
   ```

3. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

## 🚀 Setup & Usage Instructions

### 1. Generating Model Data
If you need to recalculate features from the raw inputs, use the source scripts:
```bash
python src/preprocessing/Data_preprocessing.py
python src/features/data_feature_building.py
```

### 2. Evaluating Models
To evaluate model performance and generate comparison outputs:
```bash
python src/evaluation/evaluate_models.py
```

### 3. Running the Dashboard (Local)
To launch the interactive Streamlit presentation:
```bash
streamlit run dashboard/app.py
```
The dashboard will be available at `http://localhost:8501`.

---

## 💼 Project Description (For Resume/Hackathons)
- **Engineered a scalable Drought Prediction System**, forecasting regional drought severity up to 3 months in advance utilizing heterogeneous datasets including CHIRPS rainfall, MODIS NDVI, and GLDAS soil moisture.
- **Achieved 96% accuracy and 95% F1-score** by deploying an optimized XGBoost classifier with SMOTE for handling imbalanced extreme-drought class instances.
- **Architected a robust feature pipeline**, incorporating temporal lag dynamics, customized rolling averages, and Fourier-transformed cyclical seasonal encodings.
- **Designed a professional Streamlit/Plotly dashboard** presenting actionable geospatial insights, feature importance, and interactive regional time-series heatmaps, facilitating data-driven agricultural planning.
