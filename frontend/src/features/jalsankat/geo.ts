/** Pure TypeScript geospatial utilities for JalSankat Response OS (Haversine & GeoJSON buffers). */

export function haversineDistanceKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) * Math.cos((lat2 * Math.PI) / 180) * Math.sin(dLon / 2) ** 2;
  return Number((2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))).toFixed(2));
}

export function buildGeoJsonCircleCoordinates(
  lat: number,
  lon: number,
  radiusKm: number,
  steps = 36
): [number, number][] {
  const coords: [number, number][] = [];
  const dLat = radiusKm / 110.574;
  const dLon = radiusKm / (111.32 * Math.cos((lat * Math.PI) / 180));
  for (let i = 0; i <= steps; i++) {
    const theta = (i / steps) * 2 * Math.PI;
    coords.push([lat + dLat * Math.sin(theta), lon + dLon * Math.cos(theta)]);
  }
  return coords;
}

export const VIDARBHA_DISTRICTS_ALL = [
  'Yavatmal',
  'Nagpur',
  'Amravati',
  'Wardha',
  'Akola',
  'Buldhana',
  'Washim',
  'Chandrapur',
  'Gadchiroli',
  'Gondia',
  'Bhandara',
];
