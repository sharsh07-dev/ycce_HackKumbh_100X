# India Drought Data Geospatial Visualization
# A comprehensive script for visualizing drought patterns across Indian districts

import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go
from plotly.offline import init_notebook_mode
import numpy as np
import requests
import warnings
from typing import Tuple, Optional
import seaborn as sns

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Initialize plotly (remove init_notebook_mode for PyCharm)
# init_notebook_mode(connected=True)  # Only needed for Jupyter

# Set style for matplotlib
plt.style.use('default')
sns.set_palette("viridis")


def load_drought_data(file_path: str) -> pd.DataFrame:
    """
    Load and perform initial inspection of drought prediction CSV data.

    Args:
        file_path (str): Path to the Drought_Prediction.csv file

    Returns:
        pd.DataFrame: Loaded drought data
    """
    print("Loading drought prediction data...")
    try:
        df = pd.read_csv(file_path)
        print(f"✓ Successfully loaded data: {df.shape[0]} rows, {df.shape[1]} columns")

        # Basic data inspection
        print(f"\nDataset Overview:")
        print(f"- Date range: {df['year'].min()}-{df['year'].max()}")
        print(f"- Unique districts: {df['district'].nunique()}")
        print(f"- Drought classes: {df['future_drought_class'].value_counts().to_dict()}")
        print(f"- Missing values: {df.isnull().sum().sum()}")

        return df
    except Exception as e:
        print(f"✗ Error loading data: {e}")
        raise


def load_india_districts_shapefile() -> gpd.GeoDataFrame:
    """
    Load India districts shapefile from a public source.

    Returns:
        gpd.GeoDataFrame: India districts geodataframe
    """
    print("Loading India districts shapefile...")

    # Using DataMeet's India districts GeoJSON (public dataset)
    url = "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.geojson"

    try:
        # Download and load the GeoJSON
        gdf = gpd.read_file(url)
        print(f"✓ Successfully loaded shapefile: {len(gdf)} districts")

        # Display available columns for reference
        print(f"Available columns: {list(gdf.columns)}")

        # Standardize district column name
        if 'DISTRICT' in gdf.columns:
            gdf = gdf.rename(columns={'DISTRICT': 'district'})
        elif 'District' in gdf.columns:
            gdf = gdf.rename(columns={'District': 'district'})
        elif 'NAME' in gdf.columns:
            gdf = gdf.rename(columns={'NAME': 'district'})

        return gdf
    except Exception as e:
        print(f"✗ Error loading shapefile: {e}")
        print("Trying alternative source...")

        # Alternative: Create a simple example with major cities if primary source fails
        print("Using fallback method - you may need to provide your own shapefile")
        raise


def preprocess_district_names(df: pd.DataFrame, district_col: str = 'district') -> pd.DataFrame:
    """
    Standardize district names for better matching between datasets.

    Args:
        df (pd.DataFrame): DataFrame with district column
        district_col (str): Name of the district column

    Returns:
        pd.DataFrame: DataFrame with cleaned district names
    """
    df = df.copy()

    # Store original for reference
    df[f'{district_col}_original'] = df[district_col]

    # Clean district names
    df[district_col] = (df[district_col]
                        .astype(str)
                        .str.strip()
                        .str.lower()
                        .str.replace(r'[^\w\s]', '', regex=True)  # Remove special characters
                        .str.replace(r'\s+', ' ', regex=True)  # Normalize whitespace
                        .str.strip())

    return df


def merge_datasets(drought_df: pd.DataFrame, districts_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Merge drought data with district boundaries, handling mismatches.

    Args:
        drought_df (pd.DataFrame): Drought prediction data
        districts_gdf (gpd.GeoDataFrame): Districts shapefile

    Returns:
        gpd.GeoDataFrame: Merged dataset with geometry
    """
    print("Merging datasets...")

    # Preprocess district names in both datasets
    drought_clean = preprocess_district_names(drought_df, 'district')
    districts_clean = preprocess_district_names(districts_gdf, 'district')

    # Aggregate drought data by district (taking mean values)
    # This handles multiple time periods per district
    drought_agg = drought_clean.groupby('district').agg({
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'SoilMoi_10_40': 'mean',
        'SoilMoi_40_100': 'mean',
        'SoilMoi_100_200': 'mean',
        'ndvi': 'mean',
        'ndvi_anomaly': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode()[0] if not x.empty else 'No Drought',  # Most common class
        'year': 'mean',
        'month': 'mean'
    }).reset_index()

    # Merge datasets
    merged_gdf = districts_clean.merge(drought_agg, on='district', how='left')

    # Report merge success
    total_districts = len(districts_clean)
    matched_districts = merged_gdf['rainfall_mm'].notna().sum()
    print(f"✓ Merge complete: {matched_districts}/{total_districts} districts matched")

    # Show unmatched districts for debugging
    unmatched = merged_gdf[merged_gdf['rainfall_mm'].isna()]['district'].tolist()
    if unmatched:
        print(f"Unmatched districts (first 10): {unmatched[:10]}")

    return merged_gdf


def plot_static_rainfall_map(merged_gdf: gpd.GeoDataFrame, figsize: Tuple[int, int] = (15, 12)) -> None:
    """
    Create static choropleth map showing rainfall distribution.

    Args:
        merged_gdf (gpd.GeoDataFrame): Merged dataset with geometry
        figsize (Tuple[int, int]): Figure size
    """
    print("Creating static rainfall choropleth map...")

    fig, ax = plt.subplots(1, 1, figsize=figsize)

    # Create the choropleth map
    merged_gdf.plot(
        column='rainfall_mm',
        ax=ax,
        legend=True,
        cmap='Blues',
        missing_kwds={'color': 'lightgrey', 'label': 'No Data'},
        legend_kwds={'label': 'Average Rainfall (mm)', 'shrink': 0.8}
    )

    # Customize the plot
    ax.set_title('Average Rainfall Distribution Across Indian Districts',
                 fontsize=16, fontweight='bold', pad=20)
    ax.set_xlabel('Longitude', fontsize=12)
    ax.set_ylabel('Latitude', fontsize=12)
    ax.grid(True, alpha=0.3)

    # Remove axis ticks for cleaner look
    ax.set_xticks([])
    ax.set_yticks([])

    # Add annotation
    plt.figtext(0.02, 0.02,
                'Data aggregated by district. Grey areas indicate no data available.',
                fontsize=10, style='italic')

    plt.tight_layout()
    plt.show()

    print("💡 This map helps identify spatial patterns in rainfall distribution,")
    print("   highlighting water-rich vs water-scarce regions for drought risk assessment.")


def plot_static_drought_class_map(merged_gdf: gpd.GeoDataFrame, figsize: Tuple[int, int] = (15, 12)) -> None:
    """
    Create static choropleth map showing drought class distribution.

    Args:
        merged_gdf (gpd.GeoDataFrame): Merged dataset with geometry
        figsize (Tuple[int, int]): Figure size
    """
    print("Creating static drought class choropleth map...")

    fig, ax = plt.subplots(1, 1, figsize=figsize)

    # Define custom colormap for drought classes
    drought_colors = {
        'No Drought': '#2E8B57',  # Sea Green
        'Moderate': '#FFD700',  # Gold
        'Extreme': '#DC143C'  # Crimson
    }

    # Create categorical colormap
    unique_classes = merged_gdf['future_drought_class'].dropna().unique()
    colors = [drought_colors.get(cls, '#808080') for cls in unique_classes]

    # Plot with categorical colors
    merged_gdf.plot(
        column='future_drought_class',
        ax=ax,
        categorical=True,
        legend=True,
        color=[drought_colors.get(cls, 'lightgrey') for cls in merged_gdf['future_drought_class']],
        missing_kwds={'color': 'lightgrey', 'label': 'No Data'},
        legend_kwds={'loc': 'upper left', 'bbox_to_anchor': (1.02, 1)}
    )

    # Customize the plot
    ax.set_title('Drought Risk Classification Across Indian Districts',
                 fontsize=16, fontweight='bold', pad=20)
    ax.set_xlabel('Longitude', fontsize=12)
    ax.set_ylabel('Latitude', fontsize=12)

    # Remove axis ticks
    ax.set_xticks([])
    ax.set_yticks([])

    # Add annotation
    plt.figtext(0.02, 0.02,
                'Classification based on multiple environmental factors. Grey areas indicate no data.',
                fontsize=10, style='italic')

    plt.tight_layout()
    plt.show()

    print("💡 This map reveals drought vulnerability patterns, helping prioritize")
    print("   water management and agricultural intervention strategies.")


def plot_interactive_map(merged_gdf: gpd.GeoDataFrame, variable: str = 'rainfall_mm') -> None:
    """
    Create interactive choropleth map using Plotly.

    Args:
        merged_gdf (gpd.GeoDataFrame): Merged dataset with geometry
        variable (str): Variable to visualize ('rainfall_mm', 'ndvi', etc.)
    """
    print(f"Creating interactive map for {variable}...")

    # Convert to the format plotly expects
    merged_gdf_copy = merged_gdf.copy()

    # Handle coordinate system
    if merged_gdf_copy.crs != 'EPSG:4326':
        merged_gdf_copy = merged_gdf_copy.to_crs('EPSG:4326')

    # Prepare hover data
    hover_data = {
        'district_original': True,
        'rainfall_mm': ':.1f',
        'mean_temp_c': ':.1f',
        'ndvi': ':.3f',
        'future_drought_class': True
    }

    # Set up color scale based on variable type
    if variable == 'future_drought_class':
        color_discrete_map = {
            'No Drought': '#2E8B57',
            'Moderate': '#FFD700',
            'Extreme': '#DC143C'
        }

        fig = px.choropleth_mapbox(
            merged_gdf_copy,
            geojson=merged_gdf_copy.geometry,
            locations=merged_gdf_copy.index,
            color='future_drought_class',
            color_discrete_map=color_discrete_map,
            hover_name='district_original',
            hover_data=hover_data,
            mapbox_style="carto-positron",
            zoom=4,
            center={"lat": 20.5937, "lng": 78.9629},  # Center of India
            opacity=0.7,
            title=f"Interactive Drought Risk Map of India"
        )
    else:
        # Continuous variable
        color_scale = "Viridis" if variable == 'ndvi' else "Blues"

        fig = px.choropleth_mapbox(
            merged_gdf_copy,
            geojson=merged_gdf_copy.geometry,
            locations=merged_gdf_copy.index,
            color=variable,
            color_continuous_scale=color_scale,
            hover_name='district_original',
            hover_data=hover_data,
            mapbox_style="carto-positron",
            zoom=4,
            center={"lat": 20.5937, "lng": 78.9629},
            opacity=0.7,
            title=f"Interactive {variable.replace('_', ' ').title()} Map of India"
        )

    # Update layout for better presentation
    fig.update_layout(
        title_font_size=16,
        title_x=0.5,
        height=700,
        margin={"r": 0, "t": 50, "l": 0, "b": 0}
    )

    # For PyCharm: Display in browser
    fig.show()

    # Alternative for PyCharm offline viewing:
    # fig.write_html("interactive_map.html")  # Uncomment to save as HTML file

    print("💡 Interactive maps allow detailed exploration of district-level data")
    print("   with zoom, pan, and hover capabilities for deeper insights.")


def create_summary_statistics(merged_gdf: gpd.GeoDataFrame) -> None:
    """
    Generate and display summary statistics for the merged dataset.

    Args:
        merged_gdf (gpd.GeoDataFrame): Merged dataset
    """
    print("\n" + "=" * 60)
    print("DATASET SUMMARY STATISTICS")
    print("=" * 60)

    # Data availability
    total_districts = len(merged_gdf)
    districts_with_data = merged_gdf['rainfall_mm'].notna().sum()
    coverage = (districts_with_data / total_districts) * 100

    print(f"Data Coverage: {districts_with_data}/{total_districts} districts ({coverage:.1f}%)")

    # Drought class distribution
    if 'future_drought_class' in merged_gdf.columns:
        drought_dist = merged_gdf['future_drought_class'].value_counts()
        print(f"\nDrought Classification Distribution:")
        for class_name, count in drought_dist.items():
            pct = (count / districts_with_data) * 100
            print(f"  {class_name}: {count} districts ({pct:.1f}%)")

    # Key environmental variables
    env_vars = ['rainfall_mm', 'mean_temp_c', 'ndvi', 'ndvi_anomaly']
    available_vars = [var for var in env_vars if var in merged_gdf.columns]

    if available_vars:
        print(f"\nEnvironmental Variables Summary:")
        summary_stats = merged_gdf[available_vars].describe()
        print(summary_stats.round(2))


def main_analysis_pipeline(csv_file_path: str) -> gpd.GeoDataFrame:
    """
    Complete analysis pipeline for drought data visualization.

    Args:
        csv_file_path (str): Path to the drought prediction CSV file

    Returns:
        gpd.GeoDataFrame: Final merged dataset for further analysis
    """
    print("🌍 INDIA DROUGHT ANALYSIS PIPELINE")
    print("=" * 50)

    try:
        # Step 1: Load drought data
        drought_df = load_drought_data(csv_file_path)

        # Step 2: Load India districts shapefile
        districts_gdf = load_india_districts_shapefile()

        # Step 3: Merge datasets
        merged_gdf = merge_datasets(drought_df, districts_gdf)

        # Step 4: Generate summary statistics
        create_summary_statistics(merged_gdf)

        # Step 5: Create visualizations
        print(f"\n🗺️  CREATING VISUALIZATIONS")
        print("-" * 30)

        # A) Static rainfall map
        plot_static_rainfall_map(merged_gdf)

        # B) Static drought class map
        plot_static_drought_class_map(merged_gdf)

        # C) Interactive maps
        plot_interactive_map(merged_gdf, 'rainfall_mm')

        # Additional interactive map for NDVI if available
        if 'ndvi' in merged_gdf.columns and merged_gdf['ndvi'].notna().sum() > 0:
            plot_interactive_map(merged_gdf, 'ndvi')

        # Interactive drought class map
        if 'future_drought_class' in merged_gdf.columns:
            plot_interactive_map(merged_gdf, 'future_drought_class')

        print(f"\n✅ Analysis complete! All visualizations generated successfully.")
        return merged_gdf

    except Exception as e:
        print(f"❌ Pipeline failed: {e}")
        raise


# Additional utility functions for extended analysis
def plot_correlation_matrix(merged_gdf: gpd.GeoDataFrame) -> None:
    """
    Plot correlation matrix of environmental variables.

    Args:
        merged_gdf (gpd.GeoDataFrame): Merged dataset
    """
    # Select numerical columns for correlation
    num_cols = ['rainfall_mm', 'SoilMoi_0_10', 'SoilMoi_10_40', 'SoilMoi_40_100',
                'SoilMoi_100_200', 'ndvi', 'ndvi_anomaly', 'mean_temp_c']

    available_cols = [col for col in num_cols if col in merged_gdf.columns]

    if len(available_cols) >= 3:
        plt.figure(figsize=(10, 8))
        correlation_matrix = merged_gdf[available_cols].corr()

        sns.heatmap(correlation_matrix,
                    annot=True,
                    cmap='RdYlBu_r',
                    center=0,
                    square=True,
                    fmt='.2f')

        plt.title('Environmental Variables Correlation Matrix', fontsize=14, fontweight='bold')
        plt.tight_layout()
        plt.show()

        print("💡 Correlation analysis reveals relationships between environmental factors,")
        print("   helping understand drought drivers and prediction model features.")


def export_results(merged_gdf: gpd.GeoDataFrame, output_dir: str = './') -> None:
    """
    Export results to various formats for further use.

    Args:
        merged_gdf (gpd.GeoDataFrame): Final merged dataset
        output_dir (str): Output directory path
    """
    try:
        # Export to GeoJSON for web applications
        merged_gdf.to_file(f"{output_dir}india_drought_analysis.geojson", driver='GeoJSON')

        # Export to CSV for further analysis
        df_export = merged_gdf.drop('geometry', axis=1)
        df_export.to_csv(f"{output_dir}india_drought_summary.csv", index=False)

        print(f"✓ Results exported to {output_dir}")
        print("  - india_drought_analysis.geojson (for web/GIS applications)")
        print("  - india_drought_summary.csv (for statistical analysis)")

    except Exception as e:
        print(f"⚠️  Export failed: {e}")


# ============================================================================
# MAIN EXECUTION SECTION
# ============================================================================

if __name__ == "__main__":
    # Configuration
    CSV_FILE_PATH = "Drought_Prediction.csv"  # Update this path as needed

    print("🚀 Starting India Drought Visualization Analysis")
    print("Make sure you have the following packages installed:")
    print("pip install pandas geopandas matplotlib plotly seaborn requests")
    print("\n" + "=" * 60)

    try:
        # Run the complete analysis pipeline
        final_dataset = main_analysis_pipeline(CSV_FILE_PATH)

        # Optional: Create correlation matrix
        print(f"\n📊 ADDITIONAL ANALYSIS")
        print("-" * 25)
        plot_correlation_matrix(final_dataset)

        # Optional: Export results
        # export_results(final_dataset)

        # Provide dataset for further exploration
        print(f"\n🔍 The merged dataset is available as 'final_dataset' variable")
        print(f"   Shape: {final_dataset.shape}")
        print(f"   Use it for custom analysis and additional visualizations!")

    except Exception as e:
        print(f"\n❌ Analysis failed: {e}")
        print("\nTroubleshooting tips:")
        print("1. Ensure the CSV file path is correct")
        print("2. Check internet connection for shapefile download")
        print("3. Verify all required packages are installed")
        print("4. Check that the CSV has the expected column names")

# ============================================================================
# QUICK START EXAMPLE
# ============================================================================
"""
QUICK START USAGE:

1. Save this script as 'drought_analysis.py'
2. Update CSV_FILE_PATH variable with your actual file path
3. Run in Jupyter Notebook:

   %run drought_analysis.py

OR execute individual functions:

   # Load data
   drought_data = load_drought_data("path/to/your/Drought_Prediction.csv")
   districts_map = load_india_districts_shapefile()

   # Merge and visualize
   merged_data = merge_datasets(drought_data, districts_map)
   plot_static_rainfall_map(merged_data)
   plot_interactive_map(merged_data, 'rainfall_mm')

CUSTOMIZATION OPTIONS:
- Change color schemes by modifying cmap parameters
- Adjust figure sizes in plotting functions
- Add new variables by modifying the aggregation in merge_datasets()
- Create time-series animations by filtering data by year/month
"""