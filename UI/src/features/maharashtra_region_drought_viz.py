#!/usr/bin/env python3
"""
Maharashtra Regional Drought Risk Visualization
Creates filled region maps of Maharashtra districts with drought prediction data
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
    print("GeoPandas not available. Will create simplified regional visualizations.")

def load_maharashtra_drought_data(file_path: str) -> pd.DataFrame:
    """
    Load and filter drought prediction data for Maharashtra districts only.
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

def create_maharashtra_district_polygons():
    """
    Create simplified polygon boundaries for Maharashtra districts
    """
    # Maharashtra district boundaries (simplified polygons)
    district_polygons = {
        'Ahmednagar': {
            'coords': [[74.5, 19.0], [75.0, 19.0], [75.0, 19.2], [74.5, 19.2], [74.5, 19.0]],
            'center': [74.75, 19.1]
        },
        'Akola': {
            'coords': [[76.8, 20.5], [77.2, 20.5], [77.2, 20.9], [76.8, 20.9], [76.8, 20.5]],
            'center': [77.0, 20.7]
        },
        'Amravati': {
            'coords': [[77.5, 20.8], [78.0, 20.8], [78.0, 21.1], [77.5, 21.1], [77.5, 20.8]],
            'center': [77.75, 20.95]
        },
        'Aurangabad': {
            'coords': [[75.1, 19.7], [75.5, 19.7], [75.5, 20.1], [75.1, 20.1], [75.1, 19.7]],
            'center': [75.3, 19.9]
        },
        'Beed': {
            'coords': [[75.5, 18.8], [76.0, 18.8], [76.0, 19.2], [75.5, 19.2], [75.5, 18.8]],
            'center': [75.75, 19.0]
        },
        'Bhandara': {
            'coords': [[79.4, 21.0], [79.9, 21.0], [79.9, 21.3], [79.4, 21.3], [79.4, 21.0]],
            'center': [79.65, 21.15]
        },
        'Buldhana': {
            'coords': [[76.0, 20.3], [76.4, 20.3], [76.4, 20.7], [76.0, 20.7], [76.0, 20.3]],
            'center': [76.2, 20.5]
        },
        'Chandrapur': {
            'coords': [[79.1, 19.8], [79.5, 19.8], [79.5, 20.1], [79.1, 20.1], [79.1, 19.8]],
            'center': [79.3, 19.95]
        },
        'Dhule': {
            'coords': [[74.6, 20.7], [75.0, 20.7], [75.0, 21.1], [74.6, 21.1], [74.6, 20.7]],
            'center': [74.8, 20.9]
        },
        'Gadchiroli': {
            'coords': [[79.8, 20.0], [80.2, 20.0], [80.2, 20.4], [79.8, 20.4], [79.8, 20.0]],
            'center': [80.0, 20.2]
        },
        'Gondia': {
            'coords': [[80.0, 21.3], [80.4, 21.3], [80.4, 21.6], [80.0, 21.6], [80.0, 21.3]],
            'center': [80.2, 21.45]
        },
        'Hingoli': {
            'coords': [[76.9, 19.5], [77.3, 19.5], [77.3, 19.9], [76.9, 19.9], [76.9, 19.5]],
            'center': [77.1, 19.7]
        },
        'Jalgaon': {
            'coords': [[75.3, 20.8], [75.8, 20.8], [75.8, 21.2], [75.3, 21.2], [75.3, 20.8]],
            'center': [75.55, 21.0]
        },
        'Jalna': {
            'coords': [[75.6, 19.6], [76.0, 19.6], [76.0, 20.0], [75.6, 20.0], [75.6, 19.6]],
            'center': [75.8, 19.8]
        },
        'Kolhapur': {
            'coords': [[74.0, 16.5], [74.5, 16.5], [74.5, 16.9], [74.0, 16.9], [74.0, 16.5]],
            'center': [74.25, 16.7]
        },
        'Latur': {
            'coords': [[76.3, 18.2], [76.8, 18.2], [76.8, 18.6], [76.3, 18.6], [76.3, 18.2]],
            'center': [76.55, 18.4]
        },
        'Mumbai': {
            'coords': [[72.6, 18.8], [73.0, 18.8], [73.0, 19.2], [72.6, 19.2], [72.6, 18.8]],
            'center': [72.8, 19.0]
        },
        'Mumbai City': {
            'coords': [[72.6, 18.8], [73.0, 18.8], [73.0, 19.2], [72.6, 19.2], [72.6, 18.8]],
            'center': [72.8, 19.0]
        },
        'Mumbai Suburban': {
            'coords': [[72.6, 18.8], [73.0, 18.8], [73.0, 19.2], [72.6, 19.2], [72.6, 18.8]],
            'center': [72.8, 19.0]
        },
        'Nagpur': {
            'coords': [[78.9, 21.0], [79.3, 21.0], [79.3, 21.3], [78.9, 21.3], [78.9, 21.0]],
            'center': [79.1, 21.15]
        },
        'Nanded': {
            'coords': [[77.1, 19.0], [77.5, 19.0], [77.5, 19.3], [77.1, 19.3], [77.1, 19.0]],
            'center': [77.3, 19.15]
        },
        'Nandurbar': {
            'coords': [[74.0, 21.2], [74.5, 21.2], [74.5, 21.5], [74.0, 21.5], [74.0, 21.2]],
            'center': [74.25, 21.35]
        },
        'Nashik': {
            'coords': [[73.6, 19.8], [74.0, 19.8], [74.0, 20.2], [73.6, 20.2], [73.6, 19.8]],
            'center': [73.8, 20.0]
        },
        'Osmanabad': {
            'coords': [[75.8, 18.0], [76.2, 18.0], [76.2, 18.4], [75.8, 18.4], [75.8, 18.0]],
            'center': [76.0, 18.2]
        },
        'Palghar': {
            'coords': [[72.5, 19.5], [73.0, 19.5], [73.0, 19.9], [72.5, 19.9], [72.5, 19.5]],
            'center': [72.75, 19.7]
        },
        'Parbhani': {
            'coords': [[76.5, 19.1], [77.0, 19.1], [77.0, 19.4], [76.5, 19.4], [76.5, 19.1]],
            'center': [76.75, 19.25]
        },
        'Pune': {
            'coords': [[73.6, 18.3], [74.1, 18.3], [74.1, 18.7], [73.6, 18.7], [73.6, 18.3]],
            'center': [73.85, 18.5]
        },
        'Raigad': {
            'coords': [[73.0, 18.1], [73.4, 18.1], [73.4, 18.4], [73.0, 18.4], [73.0, 18.1]],
            'center': [73.2, 18.25]
        },
        'Ratnagiri': {
            'coords': [[73.1, 16.8], [73.5, 16.8], [73.5, 17.2], [73.1, 17.2], [73.1, 16.8]],
            'center': [73.3, 17.0]
        },
        'Sangli': {
            'coords': [[74.3, 16.7], [74.8, 16.7], [74.8, 17.0], [74.3, 17.0], [74.3, 16.7]],
            'center': [74.55, 16.85]
        },
        'Satara': {
            'coords': [[73.8, 17.5], [74.2, 17.5], [74.2, 17.9], [73.8, 17.9], [73.8, 17.5]],
            'center': [74.0, 17.7]
        },
        'Sindhudurg': {
            'coords': [[73.6, 15.8], [74.1, 15.8], [74.1, 16.2], [73.6, 16.2], [73.6, 15.8]],
            'center': [73.85, 16.0]
        },
        'Solapur': {
            'coords': [[75.7, 17.5], [76.1, 17.5], [76.1, 17.9], [75.7, 17.9], [75.7, 17.5]],
            'center': [75.9, 17.7]
        },
        'Thane': {
            'coords': [[72.8, 19.0], [73.2, 19.0], [73.2, 19.4], [72.8, 19.4], [72.8, 19.0]],
            'center': [73.0, 19.2]
        },
        'Wardha': {
            'coords': [[78.4, 20.6], [78.8, 20.6], [78.8, 20.9], [78.4, 20.9], [78.4, 20.6]],
            'center': [78.6, 20.75]
        },
        'Washim': {
            'coords': [[76.9, 19.9], [77.4, 19.9], [77.4, 20.3], [76.9, 20.3], [76.9, 19.9]],
            'center': [77.15, 20.1]
        },
        'Yavatmal': {
            'coords': [[77.9, 20.2], [78.4, 20.2], [78.4, 20.6], [77.9, 20.6], [77.9, 20.2]],
            'center': [78.15, 20.4]
        }
    }
    
    return district_polygons

def calculate_drought_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate drought risk score based on rainfall patterns, soil moisture, and temperature.
    """
    print("Calculating drought risk scores...")
    
    df = df.copy()
    
    # Normalize factors (0-1 scale)
    df['rainfall_norm'] = (df['rainfall_mm'] - df['rainfall_mm'].min()) / (df['rainfall_mm'].max() - df['rainfall_mm'].min())
    df['soil_moisture_norm'] = (df['SoilMoi_0_10'] - df['SoilMoi_0_10'].min()) / (df['SoilMoi_0_10'].max() - df['SoilMoi_0_10'].min())
    df['temp_norm'] = (df['mean_temp_c'] - df['mean_temp_c'].min()) / (df['mean_temp_c'].max() - df['mean_temp_c'].min())
    
    # Calculate drought risk score (0-100)
    df['drought_risk_score'] = (
        (1 - df['rainfall_norm']) * 0.4 +      # 40% weight to low rainfall (inverted)
        (1 - df['soil_moisture_norm']) * 0.3 + # 30% weight to low soil moisture (inverted)
        df['temp_norm'] * 0.3                  # 30% weight to high temperature
    ) * 100
    
    # Categorize drought risk
    df['drought_risk_category'] = pd.cut(
        df['drought_risk_score'],
        bins=[0, 20, 40, 60, 80, 100],
        labels=['Very Low', 'Low', 'Moderate', 'High', 'Very High'],
        include_lowest=True
    )
    
    # Map drought classes to numeric values
    df['drought_class_numeric'] = df['future_drought_class'].map({
        'No Drought': 0,
        'Mild Drought': 1,
        'Moderate Drought': 2,
        'Severe Drought': 3,
        'Extreme Drought': 4
    })
    
    print(f"Drought risk scores calculated. Range: {df['drought_risk_score'].min():.1f} - {df['drought_risk_score'].max():.1f}")
    print(f"Risk categories: {df['drought_risk_category'].value_counts().to_dict()}")
    
    return df

def create_regional_drought_map(df: pd.DataFrame):
    """
    Create a regional drought map with filled district polygons
    """
    print("Creating regional drought map with filled districts...")
    
    # Get district polygons
    district_polygons = create_maharashtra_district_polygons()
    
    # Calculate average drought risk by district
    district_risk = df.groupby('district').agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else 'No Drought'
    }).reset_index()
    
    # Create custom color scale
    custom_colorscale = [
        [0.0, '#2E8B57'],      # Sea Green - Very Low Risk
        [0.25, '#90EE90'],     # Light Green - Low Risk
        [0.5, '#FFD700'],      # Gold - Moderate Risk
        [0.75, '#FF8C00'],     # Dark Orange - High Risk
        [1.0, '#DC143C']       # Crimson - Very High Risk
    ]
    
    # Create the figure
    fig = go.Figure()
    
    # Add Maharashtra state boundary
    maharashtra_outline = [
        [72.0, 15.0], [80.0, 15.0], [80.0, 22.0], [72.0, 22.0], [72.0, 15.0]
    ]
    
    fig.add_trace(go.Scattermapbox(
        mode='lines',
        lat=[coord[1] for coord in maharashtra_outline],
        lon=[coord[0] for coord in maharashtra_outline],
        line=dict(color='black', width=3),
        name='Maharashtra Boundary',
        showlegend=True
    ))
    
    # Add district polygons
    for _, district in district_risk.iterrows():
        district_name = district['district']
        if district_name in district_polygons:
            polygon_data = district_polygons[district_name]
            
            # Get color based on drought risk score
            risk_score = district['drought_risk_score']
            color_intensity = risk_score / 100
            
            # Interpolate color
            if color_intensity <= 0.25:
                color = '#2E8B57'  # Sea Green
            elif color_intensity <= 0.5:
                color = '#90EE90'  # Light Green
            elif color_intensity <= 0.75:
                color = '#FFD700'  # Gold
            elif color_intensity <= 0.9:
                color = '#FF8C00'  # Dark Orange
            else:
                color = '#DC143C'  # Crimson
            
            # Add filled polygon
            fig.add_trace(go.Scattermapbox(
                mode='lines',
                lat=[coord[1] for coord in polygon_data['coords']],
                lon=[coord[0] for coord in polygon_data['coords']],
                fill='toself',
                fillcolor=color,
                line=dict(color='white', width=2),
                name=district_name,
                showlegend=False,
                hovertemplate=f'<b>{district_name}</b><br>' +
                             f'Drought Risk: {risk_score:.1f}<br>' +
                             f'Drought Class: {district["future_drought_class"]}<br>' +
                             f'Rainfall: {district["rainfall_mm"]:.1f} mm<br>' +
                             f'Soil Moisture: {district["SoilMoi_0_10"]:.3f}<br>' +
                             f'Temperature: {district["mean_temp_c"]:.1f}°C<br>' +
                             '<extra></extra>'
            ))
    
    # Update layout
    fig.update_layout(
        title='Maharashtra Regional Drought Risk Map<br><sub>Filled regions show drought risk levels across districts</sub>',
        mapbox=dict(
            style='open-street-map',
            center=dict(lat=19.0, lon=76.0),
            zoom=6
        ),
        width=1400,
        height=900,
        title_x=0.5,
        font=dict(size=14)
    )
    
    # Save the map
    fig.write_html('maharashtra_regional_drought_map.html')
    print("Regional drought map saved as 'maharashtra_regional_drought_map.html'")
    
    return fig

def create_choropleth_regional_map(df: pd.DataFrame):
    """
    Create a proper choropleth map with filled regions
    """
    print("Creating choropleth regional map...")
    
    # Get district polygons
    district_polygons = create_maharashtra_district_polygons()
    
    # Calculate average drought risk by district
    district_risk = df.groupby('district').agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else 'No Drought'
    }).reset_index()
    
    # Categorize districts
    district_risk['risk_category'] = pd.cut(
        district_risk['drought_risk_score'],
        bins=[0, 20, 40, 60, 80, 100],
        labels=['Very Low', 'Low', 'Moderate', 'High', 'Very High'],
        include_lowest=True
    )
    
    # Color mapping
    category_colors = {
        'Very Low': '#2E8B57',    # Sea Green
        'Low': '#90EE90',         # Light Green
        'Moderate': '#FFD700',    # Gold
        'High': '#FF8C00',        # Dark Orange
        'Very High': '#DC143C'    # Crimson
    }
    
    # Create the figure
    fig = go.Figure()
    
    # Add Maharashtra state boundary
    maharashtra_outline = [
        [72.0, 15.0], [80.0, 15.0], [80.0, 22.0], [72.0, 22.0], [72.0, 15.0]
    ]
    
    fig.add_trace(go.Scattermapbox(
        mode='lines',
        lat=[coord[1] for coord in maharashtra_outline],
        lon=[coord[0] for coord in maharashtra_outline],
        line=dict(color='black', width=3),
        name='Maharashtra Boundary',
        showlegend=True
    ))
    
    # Add district polygons by category
    for category in ['Very Low', 'Low', 'Moderate', 'High', 'Very High']:
        category_data = district_risk[district_risk['risk_category'] == category]
        
        for _, district in category_data.iterrows():
            district_name = district['district']
            if district_name in district_polygons:
                polygon_data = district_polygons[district_name]
                
                # Add filled polygon
                fig.add_trace(go.Scattermapbox(
                    mode='lines',
                    lat=[coord[1] for coord in polygon_data['coords']],
                    lon=[coord[0] for coord in polygon_data['coords']],
                    fill='toself',
                    fillcolor=category_colors[category],
                    line=dict(color='white', width=2),
                    name=f'{category} Risk',
                    showlegend=True,
                    hovertemplate=f'<b>{district_name}</b><br>' +
                                 f'Risk Category: {category}<br>' +
                                 f'Drought Risk: {district["drought_risk_score"]:.1f}<br>' +
                                 f'Drought Class: {district["future_drought_class"]}<br>' +
                                 f'Rainfall: {district["rainfall_mm"]:.1f} mm<br>' +
                                 f'Soil Moisture: {district["SoilMoi_0_10"]:.3f}<br>' +
                                 f'Temperature: {district["mean_temp_c"]:.1f}°C<br>' +
                                 '<extra></extra>'
                ))
    
    # Update layout
    fig.update_layout(
        title='Maharashtra Drought Risk Choropleth Map<br><sub>Filled regions by risk category</sub>',
        mapbox=dict(
            style='open-street-map',
            center=dict(lat=19.0, lon=76.0),
            zoom=6
        ),
        width=1400,
        height=900,
        title_x=0.5,
        font=dict(size=14)
    )
    
    # Save the map
    fig.write_html('maharashtra_choropleth_regional_map.html')
    print("Choropleth regional map saved as 'maharashtra_choropleth_regional_map.html'")
    
    return fig

def create_animated_regional_map(df: pd.DataFrame):
    """
    Create animated regional map showing drought risk changes over time
    """
    print("Creating animated regional map...")
    
    # Get district polygons
    district_polygons = create_maharashtra_district_polygons()
    
    # Calculate yearly averages by district
    yearly_district_data = df.groupby(['district', 'year']).agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else 'No Drought'
    }).reset_index()
    
    # Create custom color scale
    custom_colorscale = [
        [0.0, '#2E8B57'],      # Sea Green
        [0.25, '#90EE90'],     # Light Green
        [0.5, '#FFD700'],      # Gold
        [0.75, '#FF8C00'],     # Dark Orange
        [1.0, '#DC143C']       # Crimson
    ]
    
    # Create the figure
    fig = go.Figure()
    
    # Add Maharashtra state boundary
    maharashtra_outline = [
        [72.0, 15.0], [80.0, 15.0], [80.0, 22.0], [72.0, 22.0], [72.0, 15.0]
    ]
    
    fig.add_trace(go.Scattermapbox(
        mode='lines',
        lat=[coord[1] for coord in maharashtra_outline],
        lon=[coord[0] for coord in maharashtra_outline],
        line=dict(color='black', width=3),
        name='Maharashtra Boundary',
        showlegend=True
    ))
    
    # Add district polygons for each year
    for year in sorted(yearly_district_data['year'].unique()):
        year_data = yearly_district_data[yearly_district_data['year'] == year]
        
        for _, district in year_data.iterrows():
            district_name = district['district']
            if district_name in district_polygons:
                polygon_data = district_polygons[district_name]
                
                # Get color based on drought risk score
                risk_score = district['drought_risk_score']
                color_intensity = risk_score / 100
                
                # Interpolate color
                if color_intensity <= 0.25:
                    color = '#2E8B57'  # Sea Green
                elif color_intensity <= 0.5:
                    color = '#90EE90'  # Light Green
                elif color_intensity <= 0.75:
                    color = '#FFD700'  # Gold
                elif color_intensity <= 0.9:
                    color = '#FF8C00'  # Dark Orange
                else:
                    color = '#DC143C'  # Crimson
                
                # Add filled polygon
                fig.add_trace(go.Scattermapbox(
                    mode='lines',
                    lat=[coord[1] for coord in polygon_data['coords']],
                    lon=[coord[0] for coord in polygon_data['coords']],
                    fill='toself',
                    fillcolor=color,
                    line=dict(color='white', width=2),
                    name=district_name,
                    showlegend=False,
                    hovertemplate=f'<b>{district_name}</b><br>' +
                                 f'Year: {year}<br>' +
                                 f'Drought Risk: {risk_score:.1f}<br>' +
                                 f'Drought Class: {district["future_drought_class"]}<br>' +
                                 f'Rainfall: {district["rainfall_mm"]:.1f} mm<br>' +
                                 f'Soil Moisture: {district["SoilMoi_0_10"]:.3f}<br>' +
                                 f'Temperature: {district["mean_temp_c"]:.1f}°C<br>' +
                                 '<extra></extra>',
                    visible=(year == yearly_district_data['year'].min())
                ))
    
    # Create animation frames
    frames = []
    for year in sorted(yearly_district_data['year'].unique()):
        frame_data = []
        for _, district in yearly_district_data[yearly_district_data['year'] == year].iterrows():
            district_name = district['district']
            if district_name in district_polygons:
                polygon_data = district_polygons[district_name]
                
                # Get color based on drought risk score
                risk_score = district['drought_risk_score']
                color_intensity = risk_score / 100
                
                # Interpolate color
                if color_intensity <= 0.25:
                    color = '#2E8B57'  # Sea Green
                elif color_intensity <= 0.5:
                    color = '#90EE90'  # Light Green
                elif color_intensity <= 0.75:
                    color = '#FFD700'  # Gold
                elif color_intensity <= 0.9:
                    color = '#FF8C00'  # Dark Orange
                else:
                    color = '#DC143C'  # Crimson
                
                frame_data.append(go.Scattermapbox(
                    mode='lines',
                    lat=[coord[1] for coord in polygon_data['coords']],
                    lon=[coord[0] for coord in polygon_data['coords']],
                    fill='toself',
                    fillcolor=color,
                    line=dict(color='white', width=2),
                    name=district_name,
                    showlegend=False
                ))
        
        frames.append(go.Frame(data=frame_data, name=str(year)))
    
    fig.frames = frames
    
    # Add animation controls
    fig.update_layout(
        title='Maharashtra Drought Risk Animation Over Time<br><sub>Filled regions show drought risk evolution</sub>',
        mapbox=dict(
            style='open-street-map',
            center=dict(lat=19.0, lon=76.0),
            zoom=6
        ),
        width=1400,
        height=900,
        title_x=0.5,
        font=dict(size=14),
        updatemenus=[{
            'type': 'buttons',
            'showactive': False,
            'buttons': [
                {
                    'label': 'Play',
                    'method': 'animate',
                    'args': [None, {'frame': {'duration': 1000, 'redraw': True}, 'fromcurrent': True}]
                },
                {
                    'label': 'Pause',
                    'method': 'animate',
                    'args': [[None], {'frame': {'duration': 0, 'redraw': False}, 'mode': 'immediate'}]
                }
            ]
        }]
    )
    
    # Save the animated map
    fig.write_html('maharashtra_animated_regional_map.html')
    print("Animated regional map saved as 'maharashtra_animated_regional_map.html'")
    
    return fig

def create_comprehensive_regional_dashboard(df: pd.DataFrame):
    """
    Create a comprehensive dashboard with regional drought visualizations
    """
    print("Creating comprehensive regional dashboard...")
    
    # Create all visualizations
    regional_map = create_regional_drought_map(df)
    choropleth_map = create_choropleth_regional_map(df)
    animated_map = create_animated_regional_map(df)
    
    print("All regional drought visualizations created successfully!")
    print("\nGenerated files:")
    print("- maharashtra_regional_drought_map.html (Filled regional map)")
    print("- maharashtra_choropleth_regional_map.html (Choropleth regional map)")
    print("- maharashtra_animated_regional_map.html (Animated regional map)")
    
    return {
        'regional': regional_map,
        'choropleth': choropleth_map,
        'animated': animated_map
    }

def main():
    """
    Main function to run the Maharashtra regional drought risk analysis
    """
    print("=" * 60)
    print("MAHARASHTRA REGIONAL DROUGHT RISK VISUALIZATION")
    print("=" * 60)
    
    # Load data
    csv_file = 'Drought_Prediction.csv'
    df = load_maharashtra_drought_data(csv_file)
    
    # Calculate drought risk scores
    df = calculate_drought_risk_score(df)
    
    # Create comprehensive dashboard
    dashboard = create_comprehensive_regional_dashboard(df)
    
    print("\n" + "=" * 60)
    print("REGIONAL DROUGHT ANALYSIS COMPLETE!")
    print("=" * 60)
    print("Open the HTML files in your browser to view the visualizations.")
    print("The maps show filled regions of Maharashtra districts with drought risk data.")
    print("Color gradient: Green (Low Risk) -> Yellow (Moderate) -> Orange (High) -> Red (Very High)")

if __name__ == "__main__":
    main()
