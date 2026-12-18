# Contributing to the Drought Prediction System

Thank you for your interest in contributing! Whether you're an earth-data scientist, machine learning engineer, or open-source enthusiast, your help is welcome.

## Ways to Contribute

1. **Bug Reports & Feature Requests**: 
   - Please use the GitHub Issue Tracker. Include detailed logs or screenshots of what you observe versus what you expected to happen.

2. **Code Improvements**:
   - Improve data parsing latency.
   - Fine-tune ML architectures (e.g., adding CatBoost or Transformer blocks).
   - Enhance the Streamlit Dashboard UI or Add a new geodataset.

3. **Documentation**:
   - Provide better inline code documentations, tutorials, or architecture diagrams.

## Development Setup
1. Fork the repository and clone your fork locally.
2. Create a virtual environment (`python -m venv venv`) and activate it.
3. Install dependencies: `pip install -r requirements.txt`.
4. Create a new branch: `git checkout -b feature/your-feature-name`.
5. Make your modifications. Commit with clear, descriptive messages.
6. Push to your fork: `git push origin feature/your-feature-name`.
7. Submit a Pull Request describing your changes.

### Code Style
- Use standard PEP 8 naming conventions.
- Add descriptive docstrings to all functions and classes.
- Ensure any added machine learning scripts have `random_state` defined for reproducibility.
