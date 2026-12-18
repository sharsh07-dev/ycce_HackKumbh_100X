# Maharashtra Drought and Flood Risk Visualization
# Specialized script for visualizing drought patterns and flood risk across Maharashtra districts

import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np
import requests
import warnings
from typing import Tuple, Optional, Dict, List
import seaborn as sns
import folium
from folium import plugins
import json

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Set style for matplotlib
plt.style.use('default')
sns.set_palette("viridis")

def load_maharashtra_drought_data(csv_file_path: str) -> pd.DataFrame:
    """
    Load and filter drought prediction data for Maharashtra districts only.
    
    Args:
        csv_file_path (str): Path to the Drought_Prediction.csv file
        
    Returns:
        pd.DataFrame: Filtered drought data for Maharashtra
    """
    print("Loading Maharashtra drought prediction data...")
    try:
        df = pd.read_csv(csv_file_path)
        
        # Filter for Maharashtra districts (based on the sample data we saw)
        maharashtra_districts = [
            'Ahmednagar', 'Akola', 'Amravati', 'Aurangabad', 'Bhandara', 'Bid', 'Buldana',
            'Chandrapur', 'Dhule', 'Garhchiroli', 'Gondia', 'Hingoli', 'Jalgaon', 'Jalna',
            'Kolhapur', 'Latur', 'Mumbai', 'Nagpur', 'Nanded', 'Nandurbar', 'Nashik',
            'Osmanabad', 'Parbhani', 'Pune', 'Raigad', 'Ratnagiri', 'Sangli', 'Satara',
            'Sindhudurg', 'Solapur', 'Thane', 'Wardha', 'Washim', 'Yavatmal'
        ]
        
        # Filter the dataframe for Maharashtra districts
        maharashtra_df = df[df['district'].isin(maharashtra_districts)].copy()
        
        print(f"Successfully loaded Maharashtra data: {maharashtra_df.shape[0]} rows, {maharashtra_df.shape[1]} columns")
        print(f"- Date range: {maharashtra_df['year'].min()}-{maharashtra_df['year'].max()}")
        print(f"- Unique districts: {maharashtra_df['district'].nunique()}")
        print(f"- Drought classes: {maharashtra_df['future_drought_class'].value_counts().to_dict()}")
        
        return maharashtra_df
    except Exception as e:
        print(f"Error loading data: {e}")
        raise

def get_maharashtra_districts_geojson() -> gpd.GeoDataFrame:
    """
    Get Maharashtra districts GeoJSON from a public source.
    
    Returns:
        gpd.GeoDataFrame: Maharashtra districts geodataframe
    """
    print("Loading Maharashtra districts GeoJSON...")
    
    # Using DataMeet's India districts GeoJSON and filtering for Maharashtra
    url = "https://raw.githubusercontent.com/datameet/maps/master/Districts/Census_2011/2011_Dist.geojson"
    
    try:
        # Download and load the GeoJSON
        gdf = gpd.read_file(url)
        print(f"Successfully loaded shapefile: {len(gdf)} districts")
        
        # Filter for Maharashtra
        maharashtra_gdf = gdf[gdf['ST_NM'] == 'MAHARASHTRA'].copy()
        print(f"Maharashtra districts found: {len(maharashtra_gdf)}")
        
        # Standardize district column name
        if 'DISTRICT' in maharashtra_gdf.columns:
            maharashtra_gdf = maharashtra_gdf.rename(columns={'DISTRICT': 'district'})
        elif 'District' in maharashtra_gdf.columns:
            maharashtra_gdf = maharashtra_gdf.rename(columns={'District': 'district'})
        elif 'NAME' in maharashtra_gdf.columns:
            maharashtra_gdf = maharashtra_gdf.rename(columns={'NAME': 'district'})
            
        return maharashtra_gdf
    except Exception as e:
        print(f"Error loading GeoJSON: {e}")
        print("Creating fallback visualization without district boundaries...")
        return None

def calculate_flood_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate flood risk score based on rainfall patterns and other factors.
    
    Args:
        df (pd.DataFrame): Drought prediction data
        
    Returns:
        pd.DataFrame: Data with flood risk scores
    """
    df = df.copy()
    
    # Calculate flood risk based on multiple factors
    # Higher rainfall, higher soil moisture, and lower temperature indicate higher flood risk
    
    # Normalize rainfall (higher = more flood risk)
    df['rainfall_normalized'] = (df['rainfall_mm'] - df['rainfall_mm'].min()) / (df['rainfall_mm'].max() - df['rainfall_mm'].min())
    
    # Normalize soil moisture (higher = more flood risk)
    df['soil_moisture_avg'] = df[['SoilMoi_0_10', 'SoilMoi_10_40', 'SoilMoi_40_100', 'SoilMoi_100_200']].mean(axis=1)
    df['soil_moisture_normalized'] = (df['soil_moisture_avg'] - df['soil_moisture_avg'].min()) / (df['soil_moisture_avg'].max() - df['soil_moisture_avg'].min())
    
    # Normalize temperature (lower = more flood risk, inverse relationship)
    df['temp_normalized'] = 1 - ((df['mean_temp_c'] - df['mean_temp_c'].min()) / (df['mean_temp_c'].max() - df['mean_temp_c'].min()))
    
    # Calculate composite flood risk score (0-1 scale)
    df['flood_risk_score'] = (
        df['rainfall_normalized'] * 0.4 +  # 40% weight to rainfall
        df['soil_moisture_normalized'] * 0.3 +  # 30% weight to soil moisture
        df['temp_normalized'] * 0.3  # 30% weight to temperature (inverse)
    )
    
    # Categorize flood risk levels
    df['flood_risk_level'] = pd.cut(
        df['flood_risk_score'],
        bins=[0, 0.3, 0.6, 0.8, 1.0],
        labels=['Low', 'Moderate', 'High', 'Very High'],
        include_lowest=True
    )
    
    return df

def create_flood_risk_timeline(df: pd.DataFrame) -> None:
    """
    Create a timeline visualization showing flood risk trends over years.
    
    Args:
        df (pd.DataFrame): Data with flood risk scores
    """
    print("Creating flood risk timeline visualization...")
    
    # Aggregate data by year and district
    yearly_data = df.groupby(['year', 'district']).agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'soil_moisture_avg': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Average Flood Risk Score by Year', 'Rainfall Trends', 
                       'Soil Moisture Trends', 'Temperature Trends'),
        specs=[[{"secondary_y": False}, {"secondary_y": False}],
               [{"secondary_y": False}, {"secondary_y": False}]]
    )
    
    # Plot 1: Flood risk score over time
    yearly_avg = yearly_data.groupby('year')['flood_risk_score'].mean().reset_index()
    fig.add_trace(
        go.Scatter(x=yearly_avg['year'], y=yearly_avg['flood_risk_score'],
                  mode='lines+markers', name='Avg Flood Risk',
                  line=dict(color='red', width=3)),
        row=1, col=1
    )
    
    # Plot 2: Rainfall trends
    yearly_rainfall = yearly_data.groupby('year')['rainfall_mm'].mean().reset_index()
    fig.add_trace(
        go.Scatter(x=yearly_rainfall['year'], y=yearly_rainfall['rainfall_mm'],
                  mode='lines+markers', name='Avg Rainfall (mm)',
                  line=dict(color='blue', width=3)),
        row=1, col=2
    )
    
    # Plot 3: Soil moisture trends
    yearly_soil = yearly_data.groupby('year')['soil_moisture_avg'].mean().reset_index()
    fig.add_trace(
        go.Scatter(x=yearly_soil['year'], y=yearly_soil['soil_moisture_avg'],
                  mode='lines+markers', name='Avg Soil Moisture',
                  line=dict(color='green', width=3)),
        row=2, col=1
    )
    
    # Plot 4: Temperature trends
    yearly_temp = yearly_data.groupby('year')['mean_temp_c'].mean().reset_index()
    fig.add_trace(
        go.Scatter(x=yearly_temp['year'], y=yearly_temp['mean_temp_c'],
                  mode='lines+markers', name='Avg Temperature (°C)',
                  line=dict(color='orange', width=3)),
        row=2, col=2
    )
    
    # Update layout
    fig.update_layout(
        title_text="Maharashtra Flood Risk Analysis Over Time (2015-2024)",
        title_x=0.5,
        height=800,
        showlegend=True
    )
    
    # Update axes labels
    fig.update_xaxes(title_text="Year", row=1, col=1)
    fig.update_yaxes(title_text="Flood Risk Score", row=1, col=1)
    fig.update_xaxes(title_text="Year", row=1, col=2)
    fig.update_yaxes(title_text="Rainfall (mm)", row=1, col=2)
    fig.update_xaxes(title_text="Year", row=2, col=1)
    fig.update_yaxes(title_text="Soil Moisture", row=2, col=1)
    fig.update_xaxes(title_text="Year", row=2, col=2)
    fig.update_yaxes(title_text="Temperature (°C)", row=2, col=2)
    
    fig.show()
    print("Timeline shows how flood risk factors have changed over the years")

def create_district_heatmap(df: pd.DataFrame) -> None:
    """
    Create a heatmap showing flood risk by district and year.
    
    Args:
        df (pd.DataFrame): Data with flood risk scores
    """
    print("Creating district flood risk heatmap...")
    
    # Pivot data for heatmap
    heatmap_data = df.groupby(['district', 'year'])['flood_risk_score'].mean().unstack(fill_value=0)
    
    # Create heatmap
    plt.figure(figsize=(15, 10))
    sns.heatmap(heatmap_data, 
                cmap='RdYlBu_r', 
                annot=True, 
                fmt='.2f',
                cbar_kws={'label': 'Flood Risk Score'})
    
    plt.title('Maharashtra Districts Flood Risk Heatmap (2015-2024)', 
              fontsize=16, fontweight='bold', pad=20)
    plt.xlabel('Year', fontsize=12)
    plt.ylabel('District', fontsize=12)
    plt.xticks(rotation=45)
    plt.yticks(rotation=0)
    plt.tight_layout()
    plt.show()
    
    print("Heatmap reveals which districts and years had highest flood risk")

def create_interactive_map(df: pd.DataFrame, gdf: gpd.GeoDataFrame = None) -> None:
    """
    Create an interactive map showing flood risk across Maharashtra districts.
    
    Args:
        df (pd.DataFrame): Data with flood risk scores
        gdf (gpd.GeoDataFrame): District boundaries (optional)
    """
    print("Creating interactive flood risk map...")
    
    # Aggregate data by district
    district_data = df.groupby('district').agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'soil_moisture_avg': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode()[0] if not x.empty else 'No Data'
    }).reset_index()
    
    if gdf is not None:
        # Merge with district boundaries
        merged_gdf = gdf.merge(district_data, on='district', how='left')
        
        # Convert to GeoJSON for Plotly
        merged_gdf = merged_gdf.to_crs('EPSG:4326')
        
        # Create interactive choropleth map
        fig = px.choropleth_mapbox(
            merged_gdf,
            geojson=merged_gdf.geometry,
            locations=merged_gdf.index,
            color='flood_risk_score',
            color_continuous_scale='RdYlBu_r',
            hover_name='district',
            hover_data={
                'flood_risk_score': ':.3f',
                'rainfall_mm': ':.1f',
                'soil_moisture_avg': ':.3f',
                'mean_temp_c': ':.1f',
                'future_drought_class': True
            },
            mapbox_style="carto-positron",
            zoom=6,
            center={"lat": 19.7515, "lon": 75.7139},  # Center of Maharashtra
            opacity=0.7,
            title="Maharashtra Districts Flood Risk Map"
        )
        
        fig.update_layout(
            title_font_size=16,
            title_x=0.5,
            height=700,
            margin={"r": 0, "t": 50, "l": 0, "b": 0}
        )
        
        fig.show()
    else:
        # Create a scatter plot map without district boundaries
        fig = px.scatter_mapbox(
            district_data,
            lat=[19.7515] * len(district_data),  # Approximate center of Maharashtra
            lon=[75.7139] * len(district_data),
            size='flood_risk_score',
            color='flood_risk_score',
            color_continuous_scale='RdYlBu_r',
            hover_name='district',
            hover_data={
                'flood_risk_score': ':.3f',
                'rainfall_mm': ':.1f',
                'soil_moisture_avg': ':.3f',
                'mean_temp_c': ':.1f',
                'future_drought_class': True
            },
            mapbox_style="carto-positron",
            zoom=6,
            center={"lat": 19.7515, "lon": 75.7139},
            title="Maharashtra Districts Flood Risk Map"
        )
        
        fig.update_layout(
            title_font_size=16,
            title_x=0.5,
            height=700,
            margin={"r": 0, "t": 50, "l": 0, "b": 0}
        )
        
        fig.show()
    
    print("Interactive map allows exploration of flood risk patterns across districts")

def create_flood_risk_gradient_animation(df: pd.DataFrame) -> None:
    """
    Create an animated visualization showing flood risk changes over time.
    
    Args:
        df (pd.DataFrame): Data with flood risk scores
    """
    print("Creating flood risk gradient animation...")
    
    # Aggregate data by year and district
    yearly_district_data = df.groupby(['year', 'district']).agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'soil_moisture_avg': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Create animated scatter plot
    fig = px.scatter(
        yearly_district_data,
        x='rainfall_mm',
        y='soil_moisture_avg',
        size='flood_risk_score',
        color='flood_risk_score',
        color_continuous_scale='RdYlBu_r',
        hover_name='district',
        hover_data=['mean_temp_c', 'year'],
        animation_frame='year',
        animation_group='district',
        range_x=[yearly_district_data['rainfall_mm'].min(), yearly_district_data['rainfall_mm'].max()],
        range_y=[yearly_district_data['soil_moisture_avg'].min(), yearly_district_data['soil_moisture_avg'].max()],
        title="Maharashtra Flood Risk Evolution (2015-2024)<br>Size and Color = Flood Risk Score"
    )
    
    fig.update_layout(
        title_font_size=16,
        title_x=0.5,
        height=600,
        xaxis_title="Rainfall (mm)",
        yaxis_title="Average Soil Moisture"
    )
    
    fig.show()
    print("Animation shows how flood risk factors evolved over time")

def create_summary_dashboard(df: pd.DataFrame) -> None:
    """
    Create a comprehensive summary dashboard.
    
    Args:
        df (pd.DataFrame): Data with flood risk scores
    """
    print("Creating summary dashboard...")
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=3,
        subplot_titles=('Flood Risk Distribution', 'Top 10 High Risk Districts',
                       'Flood Risk by Month', 'Risk Level Distribution',
                       'Rainfall vs Flood Risk', 'Temperature vs Flood Risk'),
        specs=[[{"type": "histogram"}, {"type": "bar"}, {"type": "bar"}],
               [{"type": "pie"}, {"type": "scatter"}, {"type": "scatter"}]]
    )
    
    # 1. Flood risk distribution
    fig.add_trace(
        go.Histogram(x=df['flood_risk_score'], name='Flood Risk Distribution', nbinsx=30),
        row=1, col=1
    )
    
    # 2. Top 10 high risk districts
    top_risk = df.groupby('district')['flood_risk_score'].mean().nlargest(10).reset_index()
    fig.add_trace(
        go.Bar(x=top_risk['district'], y=top_risk['flood_risk_score'], 
               name='Top Risk Districts'),
        row=1, col=2
    )
    
    # 3. Flood risk by month
    monthly_risk = df.groupby('month')['flood_risk_score'].mean().reset_index()
    fig.add_trace(
        go.Bar(x=monthly_risk['month'], y=monthly_risk['flood_risk_score'],
               name='Monthly Risk'),
        row=1, col=3
    )
    
    # 4. Risk level distribution
    risk_levels = df['flood_risk_level'].value_counts()
    fig.add_trace(
        go.Pie(labels=risk_levels.index, values=risk_levels.values, name='Risk Levels'),
        row=2, col=1
    )
    
    # 5. Rainfall vs Flood Risk
    fig.add_trace(
        go.Scatter(x=df['rainfall_mm'], y=df['flood_risk_score'], 
                  mode='markers', name='Rainfall vs Risk', opacity=0.6),
        row=2, col=2
    )
    
    # 6. Temperature vs Flood Risk
    fig.add_trace(
        go.Scatter(x=df['mean_temp_c'], y=df['flood_risk_score'], 
                  mode='markers', name='Temp vs Risk', opacity=0.6),
        row=2, col=3
    )
    
    # Update layout
    fig.update_layout(
        title_text="Maharashtra Flood Risk Analysis Dashboard",
        title_x=0.5,
        height=1000,
        showlegend=False
    )
    
    # Update axes labels
    fig.update_xaxes(title_text="Flood Risk Score", row=1, col=1)
    fig.update_yaxes(title_text="Frequency", row=1, col=1)
    fig.update_xaxes(title_text="District", row=1, col=2)
    fig.update_yaxes(title_text="Flood Risk Score", row=1, col=2)
    fig.update_xaxes(title_text="Month", row=1, col=3)
    fig.update_yaxes(title_text="Flood Risk Score", row=1, col=3)
    fig.update_xaxes(title_text="Rainfall (mm)", row=2, col=2)
    fig.update_yaxes(title_text="Flood Risk Score", row=2, col=2)
    fig.update_xaxes(title_text="Temperature (°C)", row=2, col=3)
    fig.update_yaxes(title_text="Flood Risk Score", row=2, col=3)
    
    fig.show()
    print("Dashboard provides comprehensive overview of flood risk patterns")

def main_maharashtra_analysis(csv_file_path: str) -> None:
    """
    Complete analysis pipeline for Maharashtra drought and flood risk visualization.
    
    Args:
        csv_file_path (str): Path to the drought prediction CSV file
    """
    print("MAHARASHTRA FLOOD RISK ANALYSIS")
    print("=" * 50)
    
    try:
        # Step 1: Load Maharashtra drought data
        maharashtra_df = load_maharashtra_drought_data(csv_file_path)
        
        # Step 2: Calculate flood risk scores
        print("\nCalculating flood risk scores...")
        maharashtra_df = calculate_flood_risk_score(maharashtra_df)
        
        # Step 3: Load district boundaries (optional)
        print("\nLoading district boundaries...")
        districts_gdf = get_maharashtra_districts_geojson()
        
        # Step 4: Create visualizations
        print(f"\nCREATING VISUALIZATIONS")
        print("-" * 30)
        
        # A) Timeline visualization
        create_flood_risk_timeline(maharashtra_df)
        
        # B) District heatmap
        create_district_heatmap(maharashtra_df)
        
        # C) Interactive map
        create_interactive_map(maharashtra_df, districts_gdf)
        
        # D) Animated gradient
        create_flood_risk_gradient_animation(maharashtra_df)
        
        # E) Summary dashboard
        create_summary_dashboard(maharashtra_df)
        
        print(f"\nMaharashtra flood risk analysis complete!")
        print(f"   Analyzed {maharashtra_df['district'].nunique()} districts over {maharashtra_df['year'].nunique()} years")
        
        return maharashtra_df
        
    except Exception as e:
        print(f"Analysis failed: {e}")
        raise

# ============================================================================
# MAIN EXECUTION SECTION
# ============================================================================

if __name__ == "__main__":
    # Configuration
    CSV_FILE_PATH = "Drought_Prediction.csv"
    
    print("Starting Maharashtra Flood Risk Visualization")
    print("=" * 60)
    
    try:
        # Run the complete analysis pipeline
        final_dataset = main_maharashtra_analysis(CSV_FILE_PATH)
        
        print(f"\nAnalysis complete! The dataset is available as 'final_dataset'")
        print(f"   Shape: {final_dataset.shape}")
        print(f"   Use it for further custom analysis!")
        
    except Exception as e:
        print(f"\nAnalysis failed: {e}")
        print("\nTroubleshooting tips:")
        print("1. Ensure the CSV file path is correct")
        print("2. Check that all required packages are installed")
        print("3. Verify that the CSV contains Maharashtra district data")
