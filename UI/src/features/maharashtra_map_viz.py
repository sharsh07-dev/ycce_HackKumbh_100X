#!/usr/bin/env python3
"""
Maharashtra Drought and Flood Risk Visualization
Creates actual maps of Maharashtra with flood risk gradients
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import warnings
warnings.filterwarnings('ignore')

# Try to import geopandas, if not available, use alternative approach
try:
    import geopandas as gpd
    from shapely.geometry import Point, Polygon
    GEOPANDAS_AVAILABLE = True
except ImportError:
    GEOPANDAS_AVAILABLE = False
    print("GeoPandas not available. Will create simplified visualizations.")

def load_maharashtra_drought_data(file_path: str) -> pd.DataFrame:
    """
    Load and filter drought prediction data for Maharashtra districts only.
    
    Args:
        file_path (str): Path to the CSV file
        
    Returns:
        pd.DataFrame: Filtered data for Maharashtra districts
    """
    print("Loading drought prediction data...")
    
    # Load the data
    df = pd.read_csv(file_path)
    print(f"Total data loaded: {df.shape[0]} rows, {df.shape[1]} columns")
    
    # Maharashtra districts (comprehensive list)
    maharashtra_districts = [
        'Ahmednagar', 'Akola', 'Amravati', 'Aurangabad', 'Beed', 'Bhandara', 
        'Buldhana', 'Chandrapur', 'Dhule', 'Gadchiroli', 'Gondia', 'Hingoli', 
        'Jalgaon', 'Jalna', 'Kolhapur', 'Latur', 'Mumbai', 'Mumbai City', 
        'Mumbai Suburban', 'Nagpur', 'Nanded', 'Nandurbar', 'Nashik', 
        'Osmanabad', 'Palghar', 'Parbhani', 'Pune', 'Raigad', 'Ratnagiri', 
        'Sangli', 'Satara', 'Sindhudurg', 'Solapur', 'Thane', 'Wardha', 
        'Washim', 'Yavatmal', 'Bombay', 'Bombay City', 'Bombay Suburban'
    ]
    
    # Filter for Maharashtra districts
    maharashtra_df = df[df['district'].isin(maharashtra_districts)].copy()
    
    print(f"Maharashtra data: {maharashtra_df.shape[0]} rows")
    print(f"Unique districts: {maharashtra_df['district'].nunique()}")
    print(f"Date range: {maharashtra_df['year'].min()}-{maharashtra_df['year'].max()}")
    
    return maharashtra_df

def create_maharashtra_coordinates():
    """
    Create approximate coordinates for Maharashtra districts
    """
    # Maharashtra district coordinates (approximate)
    district_coords = {
        'Ahmednagar': [74.75, 19.09],
        'Akola': [77.0, 20.7],
        'Amravati': [77.75, 20.93],
        'Aurangabad': [75.33, 19.88],
        'Beed': [75.75, 18.99],
        'Bhandara': [79.66, 21.17],
        'Buldhana': [76.18, 20.53],
        'Chandrapur': [79.3, 19.95],
        'Dhule': [74.78, 20.9],
        'Gadchiroli': [80.0, 20.18],
        'Gondia': [80.2, 21.45],
        'Hingoli': [77.08, 19.72],
        'Jalgaon': [75.56, 21.01],
        'Jalna': [75.88, 19.84],
        'Kolhapur': [74.23, 16.7],
        'Latur': [76.56, 18.4],
        'Mumbai': [72.83, 18.96],
        'Mumbai City': [72.83, 18.96],
        'Mumbai Suburban': [72.83, 19.1],
        'Nagpur': [79.08, 21.15],
        'Nanded': [77.32, 19.15],
        'Nandurbar': [74.24, 21.37],
        'Nashik': [73.79, 19.99],
        'Osmanabad': [76.04, 18.18],
        'Palghar': [72.75, 19.7],
        'Parbhani': [76.78, 19.25],
        'Pune': [73.86, 18.52],
        'Raigad': [73.18, 18.25],
        'Ratnagiri': [73.3, 16.99],
        'Sangli': [74.56, 16.87],
        'Satara': [74.0, 17.68],
        'Sindhudurg': [73.85, 16.0],
        'Solapur': [75.91, 17.68],
        'Thane': [72.97, 19.2],
        'Wardha': [78.6, 20.74],
        'Washim': [77.15, 20.1],
        'Yavatmal': [78.13, 20.4]
    }
    
    return district_coords

def calculate_flood_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate flood risk score based on rainfall patterns and other factors.
    Higher rainfall + higher soil moisture + lower temperature = higher flood risk
    """
    print("Calculating flood risk scores...")
    
    df = df.copy()
    
    # Normalize factors (0-1 scale)
    df['rainfall_norm'] = (df['rainfall_mm'] - df['rainfall_mm'].min()) / (df['rainfall_mm'].max() - df['rainfall_mm'].min())
    df['soil_moisture_norm'] = (df['SoilMoi_0_10'] - df['SoilMoi_0_10'].min()) / (df['SoilMoi_0_10'].max() - df['SoilMoi_0_10'].min())
    df['temp_norm'] = 1 - (df['mean_temp_c'] - df['mean_temp_c'].min()) / (df['mean_temp_c'].max() - df['mean_temp_c'].min())  # Inverted (lower temp = higher risk)
    
    # Calculate flood risk score (0-100)
    df['flood_risk_score'] = (
        df['rainfall_norm'] * 0.4 +           # 40% weight to rainfall
        df['soil_moisture_norm'] * 0.3 +      # 30% weight to soil moisture
        df['temp_norm'] * 0.3                 # 30% weight to temperature (inverted)
    ) * 100
    
    # Categorize flood risk
    df['flood_risk_category'] = pd.cut(
        df['flood_risk_score'],
        bins=[0, 25, 50, 75, 100],
        labels=['Low', 'Moderate', 'High', 'Very High'],
        include_lowest=True
    )
    
    print(f"Flood risk scores calculated. Range: {df['flood_risk_score'].min():.1f} - {df['flood_risk_score'].max():.1f}")
    print(f"Risk categories: {df['flood_risk_category'].value_counts().to_dict()}")
    
    return df

def create_maharashtra_map_visualization(df: pd.DataFrame):
    """
    Create actual map visualization of Maharashtra with flood risk
    """
    print("Creating Maharashtra map visualization...")
    
    # Get district coordinates
    district_coords = create_maharashtra_coordinates()
    
    # Calculate average flood risk by district
    district_risk = df.groupby('district').agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Add coordinates
    district_risk['lat'] = district_risk['district'].map(district_coords).str[1]
    district_risk['lon'] = district_risk['district'].map(district_coords).str[0]
    
    # Remove districts without coordinates
    district_risk = district_risk.dropna(subset=['lat', 'lon'])
    
    print(f"Creating map for {len(district_risk)} districts")
    
    # Create interactive map
    fig = px.scatter_mapbox(
        district_risk,
        lat='lat',
        lon='lon',
        size='flood_risk_score',
        color='flood_risk_score',
        hover_name='district',
        hover_data={
            'flood_risk_score': ':.1f',
            'rainfall_mm': ':.1f',
            'SoilMoi_0_10': ':.3f',
            'mean_temp_c': ':.1f',
            'lat': False,
            'lon': False
        },
        color_continuous_scale='Reds',
        size_max=30,
        zoom=6,
        center={'lat': 19.0, 'lon': 76.0},
        title='Maharashtra Flood Risk Map<br><sub>Size and color indicate flood risk score</sub>',
        mapbox_style='open-street-map'
    )
    
    fig.update_layout(
        width=1000,
        height=700,
        title_x=0.5,
        font=dict(size=12)
    )
    
    # Save the map
    fig.write_html('maharashtra_flood_risk_map.html')
    print("Map saved as 'maharashtra_flood_risk_map.html'")
    
    return fig

def create_choropleth_map(df: pd.DataFrame):
    """
    Create a choropleth-style map using scatter plot with district boundaries
    """
    print("Creating choropleth-style map...")
    
    # Get district coordinates
    district_coords = create_maharashtra_coordinates()
    
    # Calculate average flood risk by district
    district_risk = df.groupby('district').agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Add coordinates
    district_risk['lat'] = district_risk['district'].map(district_coords).str[1]
    district_risk['lon'] = district_risk['district'].map(district_coords).str[0]
    
    # Remove districts without coordinates
    district_risk = district_risk.dropna(subset=['lat', 'lon'])
    
    # Create choropleth-style map
    fig = go.Figure()
    
    # Add Maharashtra outline (simplified)
    maharashtra_outline = [
        [72.0, 15.0], [80.0, 15.0], [80.0, 22.0], [72.0, 22.0], [72.0, 15.0]
    ]
    
    fig.add_trace(go.Scattermapbox(
        mode='lines',
        lat=[coord[1] for coord in maharashtra_outline],
        lon=[coord[0] for coord in maharashtra_outline],
        line=dict(color='black', width=2),
        name='Maharashtra Boundary',
        showlegend=True
    ))
    
    # Add district markers
    fig.add_trace(go.Scattermapbox(
        mode='markers',
        lat=district_risk['lat'],
        lon=district_risk['lon'],
        marker=dict(
            size=20,
            color=district_risk['flood_risk_score'],
            colorscale='Reds',
            showscale=True,
            colorbar=dict(title="Flood Risk Score")
        ),
        text=district_risk['district'],
        hovertemplate='<b>%{text}</b><br>' +
                     'Flood Risk: %{marker.color:.1f}<br>' +
                     'Rainfall: %{customdata[0]:.1f} mm<br>' +
                     'Soil Moisture: %{customdata[1]:.3f}<br>' +
                     'Temperature: %{customdata[2]:.1f}°C<br>' +
                     '<extra></extra>',
        customdata=district_risk[['rainfall_mm', 'SoilMoi_0_10', 'mean_temp_c']],
        name='Districts'
    ))
    
    fig.update_layout(
        title='Maharashtra Flood Risk Choropleth Map<br><sub>Color intensity shows flood risk level</sub>',
        mapbox=dict(
            style='open-street-map',
            center=dict(lat=19.0, lon=76.0),
            zoom=6
        ),
        width=1000,
        height=700,
        title_x=0.5
    )
    
    # Save the map
    fig.write_html('maharashtra_choropleth_map.html')
    print("Choropleth map saved as 'maharashtra_choropleth_map.html'")
    
    return fig

def create_timeline_visualization(df: pd.DataFrame):
    """
    Create timeline visualization of flood risk over years
    """
    print("Creating timeline visualization...")
    
    # Calculate yearly averages
    yearly_data = df.groupby('year').agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Flood Risk Score Over Time', 'Rainfall Over Time', 
                       'Soil Moisture Over Time', 'Temperature Over Time'),
        specs=[[{'secondary_y': False}, {'secondary_y': False}],
             [{'secondary_y': False}, {'secondary_y': False}]]
    )
    
    # Flood Risk Score
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['flood_risk_score'],
                  mode='lines+markers', name='Flood Risk Score',
                  line=dict(color='red', width=3)),
        row=1, col=1
    )
    
    # Rainfall
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['rainfall_mm'],
                  mode='lines+markers', name='Rainfall (mm)',
                  line=dict(color='blue', width=3)),
        row=1, col=2
    )
    
    # Soil Moisture
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['SoilMoi_0_10'],
                  mode='lines+markers', name='Soil Moisture',
                  line=dict(color='green', width=3)),
        row=2, col=1
    )
    
    # Temperature
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['mean_temp_c'],
                  mode='lines+markers', name='Temperature (°C)',
                  line=dict(color='orange', width=3)),
        row=2, col=2
    )
    
    fig.update_layout(
        title='Maharashtra Flood Risk Timeline Analysis',
        height=600,
        showlegend=True,
        title_x=0.5
    )
    
    # Save the timeline
    fig.write_html('maharashtra_timeline.html')
    print("Timeline saved as 'maharashtra_timeline.html'")
    
    return fig

def create_heatmap_visualization(df: pd.DataFrame):
    """
    Create heatmap of flood risk by district and year
    """
    print("Creating heatmap visualization...")
    
    # Create pivot table for heatmap
    heatmap_data = df.pivot_table(
        values='flood_risk_score',
        index='district',
        columns='year',
        aggfunc='mean'
    )
    
    # Create heatmap
    fig = px.imshow(
        heatmap_data,
        color_continuous_scale='Reds',
        title='Maharashtra Flood Risk Heatmap by District and Year',
        labels=dict(x="Year", y="District", color="Flood Risk Score")
    )
    
    fig.update_layout(
        width=1000,
        height=600,
        title_x=0.5
    )
    
    # Save the heatmap
    fig.write_html('maharashtra_heatmap.html')
    print("Heatmap saved as 'maharashtra_heatmap.html'")
    
    return fig

def create_animated_map(df: pd.DataFrame):
    """
    Create animated map showing flood risk changes over time
    """
    print("Creating animated map...")
    
    # Get district coordinates
    district_coords = create_maharashtra_coordinates()
    
    # Calculate yearly averages by district
    yearly_district_data = df.groupby(['district', 'year']).agg({
        'flood_risk_score': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Add coordinates
    yearly_district_data['lat'] = yearly_district_data['district'].map(district_coords).str[1]
    yearly_district_data['lon'] = yearly_district_data['district'].map(district_coords).str[0]
    
    # Remove districts without coordinates
    yearly_district_data = yearly_district_data.dropna(subset=['lat', 'lon'])
    
    # Create animated map
    fig = px.scatter_mapbox(
        yearly_district_data,
        lat='lat',
        lon='lon',
        size='flood_risk_score',
        color='flood_risk_score',
        hover_name='district',
        hover_data={
            'flood_risk_score': ':.1f',
            'rainfall_mm': ':.1f',
            'SoilMoi_0_10': ':.3f',
            'mean_temp_c': ':.1f',
            'lat': False,
            'lon': False
        },
        color_continuous_scale='Reds',
        size_max=30,
        animation_frame='year',
        animation_group='district',
        zoom=6,
        center={'lat': 19.0, 'lon': 76.0},
        title='Maharashtra Flood Risk Animation Over Time',
        mapbox_style='open-street-map'
    )
    
    fig.update_layout(
        width=1000,
        height=700,
        title_x=0.5
    )
    
    # Save the animated map
    fig.write_html('maharashtra_animated_map.html')
    print("Animated map saved as 'maharashtra_animated_map.html'")
    
    return fig

def create_comprehensive_dashboard(df: pd.DataFrame):
    """
    Create a comprehensive dashboard with all visualizations
    """
    print("Creating comprehensive dashboard...")
    
    # Create all visualizations
    map_fig = create_maharashtra_map_visualization(df)
    choropleth_fig = create_choropleth_map(df)
    timeline_fig = create_timeline_visualization(df)
    heatmap_fig = create_heatmap_visualization(df)
    animated_fig = create_animated_map(df)
    
    print("All visualizations created successfully!")
    print("\nGenerated files:")
    print("- maharashtra_flood_risk_map.html (Interactive map)")
    print("- maharashtra_choropleth_map.html (Choropleth map)")
    print("- maharashtra_timeline.html (Timeline analysis)")
    print("- maharashtra_heatmap.html (District-year heatmap)")
    print("- maharashtra_animated_map.html (Animated map)")
    
    return {
        'map': map_fig,
        'choropleth': choropleth_fig,
        'timeline': timeline_fig,
        'heatmap': heatmap_fig,
        'animated': animated_fig
    }

def main():
    """
    Main function to run the Maharashtra flood risk analysis
    """
    print("=" * 60)
    print("MAHARASHTRA FLOOD RISK VISUALIZATION")
    print("=" * 60)
    
    # Load data
    csv_file = 'Drought_Prediction.csv'
    df = load_maharashtra_drought_data(csv_file)
    
    # Calculate flood risk scores
    df = calculate_flood_risk_score(df)
    
    # Create comprehensive dashboard
    dashboard = create_comprehensive_dashboard(df)
    
    print("\n" + "=" * 60)
    print("ANALYSIS COMPLETE!")
    print("=" * 60)
    print("Open the HTML files in your browser to view the visualizations.")
    print("The maps show actual Maharashtra districts with flood risk data.")

if __name__ == "__main__":
    main()
