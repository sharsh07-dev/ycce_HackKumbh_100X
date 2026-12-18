#!/usr/bin/env python3
"""
Maharashtra Drought Risk Visualization
Creates actual maps of Maharashtra with drought risk gradients and better color differentiation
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

def calculate_drought_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate drought risk score based on rainfall patterns, soil moisture, and temperature.
    Lower rainfall + lower soil moisture + higher temperature = higher drought risk
    """
    print("Calculating drought risk scores...")
    
    df = df.copy()
    
    # Normalize factors (0-1 scale)
    df['rainfall_norm'] = (df['rainfall_mm'] - df['rainfall_mm'].min()) / (df['rainfall_mm'].max() - df['rainfall_mm'].min())
    df['soil_moisture_norm'] = (df['SoilMoi_0_10'] - df['SoilMoi_0_10'].min()) / (df['SoilMoi_0_10'].max() - df['SoilMoi_0_10'].min())
    df['temp_norm'] = (df['mean_temp_c'] - df['mean_temp_c'].min()) / (df['mean_temp_c'].max() - df['mean_temp_c'].min())
    
    # Calculate drought risk score (0-100)
    # Higher temperature + lower rainfall + lower soil moisture = higher drought risk
    df['drought_risk_score'] = (
        (1 - df['rainfall_norm']) * 0.4 +      # 40% weight to low rainfall (inverted)
        (1 - df['soil_moisture_norm']) * 0.3 + # 30% weight to low soil moisture (inverted)
        df['temp_norm'] * 0.3                  # 30% weight to high temperature
    ) * 100
    
    # Categorize drought risk with better differentiation
    df['drought_risk_category'] = pd.cut(
        df['drought_risk_score'],
        bins=[0, 20, 40, 60, 80, 100],
        labels=['Very Low', 'Low', 'Moderate', 'High', 'Very High'],
        include_lowest=True
    )
    
    # Also use the existing drought class for comparison
    df['drought_class_numeric'] = df['future_drought_class'].map({
        'No Drought': 0,
        'Mild Drought': 1,
        'Moderate Drought': 2,
        'Severe Drought': 3,
        'Extreme Drought': 4
    })
    
    print(f"Drought risk scores calculated. Range: {df['drought_risk_score'].min():.1f} - {df['drought_risk_score'].max():.1f}")
    print(f"Risk categories: {df['drought_risk_category'].value_counts().to_dict()}")
    print(f"Drought classes: {df['future_drought_class'].value_counts().to_dict()}")
    
    return df

def create_maharashtra_drought_map(df: pd.DataFrame):
    """
    Create actual map visualization of Maharashtra with drought risk using better colors
    """
    print("Creating Maharashtra drought risk map...")
    
    # Get district coordinates
    district_coords = create_maharashtra_coordinates()
    
    # Calculate average drought risk by district
    district_risk = df.groupby('district').agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else 'No Drought'
    }).reset_index()
    
    # Add coordinates
    district_risk['lat'] = district_risk['district'].map(district_coords).str[1]
    district_risk['lon'] = district_risk['district'].map(district_coords).str[0]
    
    # Remove districts without coordinates
    district_risk = district_risk.dropna(subset=['lat', 'lon'])
    
    print(f"Creating map for {len(district_risk)} districts")
    
    # Create custom color scale for better differentiation
    custom_colorscale = [
        [0.0, '#2E8B57'],      # Sea Green - Very Low Risk
        [0.25, '#90EE90'],     # Light Green - Low Risk
        [0.5, '#FFD700'],      # Gold - Moderate Risk
        [0.75, '#FF8C00'],     # Dark Orange - High Risk
        [1.0, '#DC143C']       # Crimson - Very High Risk
    ]
    
    # Create interactive map
    fig = px.scatter_mapbox(
        district_risk,
        lat='lat',
        lon='lon',
        size='drought_risk_score',
        color='drought_risk_score',
        hover_name='district',
        hover_data={
            'drought_risk_score': ':.1f',
            'future_drought_class': True,
            'rainfall_mm': ':.1f',
            'SoilMoi_0_10': ':.3f',
            'mean_temp_c': ':.1f',
            'lat': False,
            'lon': False
        },
        color_continuous_scale=custom_colorscale,
        size_max=35,
        zoom=6,
        center={'lat': 19.0, 'lon': 76.0},
        title='Maharashtra Drought Risk Map<br><sub>Size and color indicate drought risk level</sub>',
        mapbox_style='open-street-map'
    )
    
    # Update colorbar
    fig.update_traces(
        marker=dict(
            opacity=0.8
        )
    )
    
    fig.update_layout(
        width=1200,
        height=800,
        title_x=0.5,
        font=dict(size=14),
        coloraxis_colorbar=dict(
            title="Drought Risk Score",
            tickmode="array",
            tickvals=[0, 25, 50, 75, 100],
            ticktext=["Very Low", "Low", "Moderate", "High", "Very High"]
        )
    )
    
    # Save the map
    fig.write_html('maharashtra_drought_risk_map.html')
    print("Map saved as 'maharashtra_drought_risk_map.html'")
    
    return fig

def create_drought_choropleth_map(df: pd.DataFrame):
    """
    Create a choropleth-style map using drought risk categories with better colors
    """
    print("Creating drought choropleth-style map...")
    
    # Get district coordinates
    district_coords = create_maharashtra_coordinates()
    
    # Calculate average drought risk by district
    district_risk = df.groupby('district').agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else 'No Drought'
    }).reset_index()
    
    # Add coordinates
    district_risk['lat'] = district_risk['district'].map(district_coords).str[1]
    district_risk['lon'] = district_risk['district'].map(district_coords).str[0]
    
    # Remove districts without coordinates
    district_risk = district_risk.dropna(subset=['lat', 'lon'])
    
    # Create custom color mapping for categories
    category_colors = {
        'Very Low': '#2E8B57',    # Sea Green
        'Low': '#90EE90',         # Light Green
        'Moderate': '#FFD700',    # Gold
        'High': '#FF8C00',        # Dark Orange
        'Very High': '#DC143C'    # Crimson
    }
    
    # Categorize districts
    district_risk['risk_category'] = pd.cut(
        district_risk['drought_risk_score'],
        bins=[0, 20, 40, 60, 80, 100],
        labels=['Very Low', 'Low', 'Moderate', 'High', 'Very High'],
        include_lowest=True
    )
    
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
        line=dict(color='black', width=3),
        name='Maharashtra Boundary',
        showlegend=True
    ))
    
    # Add district markers by category
    for category in ['Very Low', 'Low', 'Moderate', 'High', 'Very High']:
        category_data = district_risk[district_risk['risk_category'] == category]
        if len(category_data) > 0:
            fig.add_trace(go.Scattermapbox(
                mode='markers',
                lat=category_data['lat'],
                lon=category_data['lon'],
                marker=dict(
                    size=25,
                    color=category_colors[category],
                    opacity=0.8
                ),
                text=category_data['district'],
                hovertemplate='<b>%{text}</b><br>' +
                             'Risk Category: ' + category + '<br>' +
                             'Drought Risk: %{customdata[0]:.1f}<br>' +
                             'Drought Class: %{customdata[1]}<br>' +
                             'Rainfall: %{customdata[2]:.1f} mm<br>' +
                             'Soil Moisture: %{customdata[3]:.3f}<br>' +
                             'Temperature: %{customdata[4]:.1f}°C<br>' +
                             '<extra></extra>',
                customdata=category_data[['drought_risk_score', 'future_drought_class', 'rainfall_mm', 'SoilMoi_0_10', 'mean_temp_c']],
                name=f'{category} Risk'
            ))
    
    fig.update_layout(
        title='Maharashtra Drought Risk Choropleth Map<br><sub>Color indicates drought risk category</sub>',
        mapbox=dict(
            style='open-street-map',
            center=dict(lat=19.0, lon=76.0),
            zoom=6
        ),
        width=1200,
        height=800,
        title_x=0.5,
        font=dict(size=14)
    )
    
    # Save the map
    fig.write_html('maharashtra_drought_choropleth_map.html')
    print("Choropleth map saved as 'maharashtra_drought_choropleth_map.html'")
    
    return fig

def create_drought_timeline_visualization(df: pd.DataFrame):
    """
    Create timeline visualization of drought risk over years
    """
    print("Creating drought timeline visualization...")
    
    # Calculate yearly averages
    yearly_data = df.groupby('year').agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean'
    }).reset_index()
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Drought Risk Score Over Time', 'Rainfall Over Time', 
                       'Soil Moisture Over Time', 'Temperature Over Time'),
        specs=[[{'secondary_y': False}, {'secondary_y': False}],
             [{'secondary_y': False}, {'secondary_y': False}]]
    )
    
    # Drought Risk Score
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['drought_risk_score'],
                  mode='lines+markers', name='Drought Risk Score',
                  line=dict(color='#DC143C', width=4),
                  marker=dict(size=8)),
        row=1, col=1
    )
    
    # Rainfall
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['rainfall_mm'],
                  mode='lines+markers', name='Rainfall (mm)',
                  line=dict(color='#4169E1', width=4),
                  marker=dict(size=8)),
        row=1, col=2
    )
    
    # Soil Moisture
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['SoilMoi_0_10'],
                  mode='lines+markers', name='Soil Moisture',
                  line=dict(color='#228B22', width=4),
                  marker=dict(size=8)),
        row=2, col=1
    )
    
    # Temperature
    fig.add_trace(
        go.Scatter(x=yearly_data['year'], y=yearly_data['mean_temp_c'],
                  mode='lines+markers', name='Temperature (°C)',
                  line=dict(color='#FF8C00', width=4),
                  marker=dict(size=8)),
        row=2, col=2
    )
    
    fig.update_layout(
        title='Maharashtra Drought Risk Timeline Analysis',
        height=700,
        showlegend=True,
        title_x=0.5,
        font=dict(size=14)
    )
    
    # Save the timeline
    fig.write_html('maharashtra_drought_timeline.html')
    print("Timeline saved as 'maharashtra_drought_timeline.html'")
    
    return fig

def create_drought_heatmap_visualization(df: pd.DataFrame):
    """
    Create heatmap of drought risk by district and year with better colors
    """
    print("Creating drought heatmap visualization...")
    
    # Create pivot table for heatmap
    heatmap_data = df.pivot_table(
        values='drought_risk_score',
        index='district',
        columns='year',
        aggfunc='mean'
    )
    
    # Create custom colorscale
    custom_colorscale = [
        [0.0, '#2E8B57'],      # Sea Green
        [0.25, '#90EE90'],     # Light Green
        [0.5, '#FFD700'],      # Gold
        [0.75, '#FF8C00'],     # Dark Orange
        [1.0, '#DC143C']       # Crimson
    ]
    
    # Create heatmap
    fig = px.imshow(
        heatmap_data,
        color_continuous_scale=custom_colorscale,
        title='Maharashtra Drought Risk Heatmap by District and Year',
        labels=dict(x="Year", y="District", color="Drought Risk Score"),
        aspect="auto"
    )
    
    fig.update_layout(
        width=1200,
        height=800,
        title_x=0.5,
        font=dict(size=14)
    )
    
    # Save the heatmap
    fig.write_html('maharashtra_drought_heatmap.html')
    print("Heatmap saved as 'maharashtra_drought_heatmap.html'")
    
    return fig

def create_drought_animated_map(df: pd.DataFrame):
    """
    Create animated map showing drought risk changes over time
    """
    print("Creating drought animated map...")
    
    # Get district coordinates
    district_coords = create_maharashtra_coordinates()
    
    # Calculate yearly averages by district
    yearly_district_data = df.groupby(['district', 'year']).agg({
        'drought_risk_score': 'mean',
        'drought_class_numeric': 'mean',
        'rainfall_mm': 'mean',
        'SoilMoi_0_10': 'mean',
        'mean_temp_c': 'mean',
        'future_drought_class': lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else 'No Drought'
    }).reset_index()
    
    # Add coordinates
    yearly_district_data['lat'] = yearly_district_data['district'].map(district_coords).str[1]
    yearly_district_data['lon'] = yearly_district_data['district'].map(district_coords).str[0]
    
    # Remove districts without coordinates
    yearly_district_data = yearly_district_data.dropna(subset=['lat', 'lon'])
    
    # Create custom color scale
    custom_colorscale = [
        [0.0, '#2E8B57'],      # Sea Green
        [0.25, '#90EE90'],     # Light Green
        [0.5, '#FFD700'],      # Gold
        [0.75, '#FF8C00'],     # Dark Orange
        [1.0, '#DC143C']       # Crimson
    ]
    
    # Create animated map
    fig = px.scatter_mapbox(
        yearly_district_data,
        lat='lat',
        lon='lon',
        size='drought_risk_score',
        color='drought_risk_score',
        hover_name='district',
        hover_data={
            'drought_risk_score': ':.1f',
            'future_drought_class': True,
            'rainfall_mm': ':.1f',
            'SoilMoi_0_10': ':.3f',
            'mean_temp_c': ':.1f',
            'lat': False,
            'lon': False
        },
        color_continuous_scale=custom_colorscale,
        size_max=35,
        animation_frame='year',
        animation_group='district',
        zoom=6,
        center={'lat': 19.0, 'lon': 76.0},
        title='Maharashtra Drought Risk Animation Over Time',
        mapbox_style='open-street-map'
    )
    
    fig.update_traces(
        marker=dict(
            opacity=0.8
        )
    )
    
    fig.update_layout(
        width=1200,
        height=800,
        title_x=0.5,
        font=dict(size=14),
        coloraxis_colorbar=dict(
            title="Drought Risk Score",
            tickmode="array",
            tickvals=[0, 25, 50, 75, 100],
            ticktext=["Very Low", "Low", "Moderate", "High", "Very High"]
        )
    )
    
    # Save the animated map
    fig.write_html('maharashtra_drought_animated_map.html')
    print("Animated map saved as 'maharashtra_drought_animated_map.html'")
    
    return fig

def create_drought_summary_dashboard(df: pd.DataFrame):
    """
    Create a comprehensive dashboard with drought risk analysis
    """
    print("Creating drought summary dashboard...")
    
    # Create all visualizations
    map_fig = create_maharashtra_drought_map(df)
    choropleth_fig = create_drought_choropleth_map(df)
    timeline_fig = create_drought_timeline_visualization(df)
    heatmap_fig = create_drought_heatmap_visualization(df)
    animated_fig = create_drought_animated_map(df)
    
    print("All drought visualizations created successfully!")
    print("\nGenerated files:")
    print("- maharashtra_drought_risk_map.html (Interactive drought map)")
    print("- maharashtra_drought_choropleth_map.html (Drought choropleth map)")
    print("- maharashtra_drought_timeline.html (Drought timeline analysis)")
    print("- maharashtra_drought_heatmap.html (District-year drought heatmap)")
    print("- maharashtra_drought_animated_map.html (Animated drought map)")
    
    return {
        'map': map_fig,
        'choropleth': choropleth_fig,
        'timeline': timeline_fig,
        'heatmap': heatmap_fig,
        'animated': animated_fig
    }

def main():
    """
    Main function to run the Maharashtra drought risk analysis
    """
    print("=" * 60)
    print("MAHARASHTRA DROUGHT RISK VISUALIZATION")
    print("=" * 60)
    
    # Load data
    csv_file = 'Drought_Prediction.csv'
    df = load_maharashtra_drought_data(csv_file)
    
    # Calculate drought risk scores
    df = calculate_drought_risk_score(df)
    
    # Create comprehensive dashboard
    dashboard = create_drought_summary_dashboard(df)
    
    print("\n" + "=" * 60)
    print("DROUGHT ANALYSIS COMPLETE!")
    print("=" * 60)
    print("Open the HTML files in your browser to view the visualizations.")
    print("The maps show actual Maharashtra districts with drought risk data.")
    print("Color gradient: Green (Low Risk) -> Yellow (Moderate) -> Orange (High) -> Red (Very High)")

if __name__ == "__main__":
    main()
