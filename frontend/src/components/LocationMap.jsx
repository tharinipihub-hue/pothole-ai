import {MapContainer,TileLayer,Marker,Popup}from'react-leaflet';import L from'leaflet';
const icon=L.divIcon({className:'map-pin',html:'●',iconSize:[20,20]});
export default function LocationMap({location}){if(!location)return null;const pos=[location.latitude,location.longitude];return <div className="map"><MapContainer center={pos} zoom={16} scrollWheelZoom={false}><TileLayer attribution="© OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/><Marker position={pos} icon={icon}><Popup>Pothole report location</Popup></Marker></MapContainer></div>}
