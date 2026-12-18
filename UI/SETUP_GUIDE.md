# ⚙️ Setup and Execution Guide

Follow these steps to replicate the environment, perform model training, and launch the interactive dashboard on your local machine.

## 1. Prerequisites
Ensure you have the following installed on your system:
- **Python 3.9+** (Tested up to Python 3.11)
- Git

## 2. Setting Up the Environment

1. **Open a terminal (or command prompt)** and clone the repository:
   ```bash
   git clone https://github.com/Sud2005/maharashtra-drought-prediction.git
   cd maharashtra-drought-prediction
   ```

2. **Create a virtual environment** to isolate project dependencies:
   * Windows:
     ```cmd
     python -m venv venv
     venv\Scripts\activate
     ```
   * macOS / Linux:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install the required packages**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

## 3. Running the Pipeline

The project is modularized. Follow the sequential steps if executing from scratch.

### A. Data Preprocessing & Feature Engineering
*This step cleans the raw climate data, computes Standardized Precipitation Indices (SPI/SPEI), and builds the time-series lags.*
```bash
python src/preprocessing/Data_preprocessing.py
python src/features/data_feature_building.py
```
*Outputs are saved to the `data/` directory.*

### B. Model Training & Evaluation
*This script will load the processed data, execute a time-series cross-validation strategy, optimize XGBoost hyper-parameters using GridSearchCV, extract SHAP explainability values, and generate model performance metrics.*
```bash
python src/models/train_models.py
```
*Trained model artifacts are serialized to `src/models/` and performance charts to `dashboard/`.*

## 4. Running the Dashboard locally
The presentation layer is built utilizing Streamlit and Plotly for high-end UI aesthetics.

1. **Ensure the virtual environment is activated.**
2. **Execute the Streamlit application:**
   ```bash
   streamlit run dashboard/app.py
   ```
3. A new browser tab automatically opens routing to `http://localhost:8501`.
4. You can now interact with the drought severity heatmaps, environmental timelines, and ML performance metrics.
