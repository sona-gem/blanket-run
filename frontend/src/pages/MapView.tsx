import { useEffect, useState } from "react";
import { divIcon, latLng } from "leaflet";
import { MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { useOverview } from "../hooks/useOverview";
import type { UserSession } from "../lib/session";
import "./MapView.css";

const pointIcon = divIcon({ className: "location-pin collection-pin", iconSize: [18, 18] });
const shelterIcon = divIcon({ className: "location-pin shelter-pin", iconSize: [18, 18] });
const mapPadding: [number, number] = [24, 24];

function FitLocations({ bounds }: { bounds: [[number, number], [number, number]] }) {
  const map = useMap();
  const [[south, west], [north, east]] = bounds;

  useEffect(() => {
    map.fitBounds(
      [
        [south, west],
        [north, east],
      ],
      { padding: mapPadding, maxZoom: 14 },
    );
  }, [map, south, west, north, east]);

  return null;
}

export function MapView({ session }: { session: UserSession }) {
  const { data, error, loading, refresh } = useOverview();
  const [pointId, setPointId] = useState("");
  const [tilesUnavailable, setTilesUnavailable] = useState(false);
  const points = data?.points ?? [];
  const shelters = data?.shelters ?? [];
  const origin = points.find((point) => point.pointId === pointId);
  const rankedShelters = shelters.map((shelter) => ({
    ...shelter,
    distanceKm: origin
      ? latLng(origin.lat, origin.lng).distanceTo(latLng(shelter.lat, shelter.lng)) / 1000
      : undefined,
  }));
  if (origin) {
    rankedShelters.sort((a, b) => (a.distanceKm ?? 0) - (b.distanceKm ?? 0));
  }

  const locations = [...points, ...shelters];
  const lats = locations.map(({ lat }) => lat);
  const lngs = locations.map(({ lng }) => lng);
  const bounds: [[number, number], [number, number]] = [
    [Math.min(...lats), Math.min(...lngs)],
    [Math.max(...lats), Math.max(...lngs)],
  ];

  return (
    <section className="stack">
      <div className="page-heading">
        <div>
          <h2>Nearby collection points and shelters</h2>
          <p className="muted">Choose a collection point to find its closest shelters.</p>
        </div>
        {points.length > 0 && (
          <label className="field nearest-picker">
            <span className="field-label">Distance from</span>
            <select
              value={origin?.pointId ?? ""}
              onChange={(event) => setPointId(event.target.value)}
            >
              <option value="">All locations</option>
              {points.map((point) => (
                <option key={point.pointId} value={point.pointId}>
                  {point.name}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {loading && <p role="status">Loading locations…</p>}
      {error && (
        <div className="banner banner-error" role="alert">
          <p>Could not load locations: {error.message}</p>
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Retry
          </button>
        </div>
      )}
      {data && locations.length === 0 && (
        <div className="empty-state">
          <p>Ask a coordinator to add stock or shelter requests to see locations here.</p>
        </div>
      )}
      {locations.length > 0 && (
        <>
          <div className="map-key" aria-label="Map legend">
            <span>
              <i className="location-pin collection-pin" aria-hidden="true" /> Collection point
            </span>
            <span>
              <i className="location-pin shelter-pin" aria-hidden="true" /> Shelter
            </span>
          </div>
          <div role="region" aria-label="Collection and shelter locations">
            <MapContainer
              className="pickup-map"
              bounds={bounds}
              boundsOptions={{ padding: mapPadding, maxZoom: 14 }}
            >
              <FitLocations bounds={bounds} />
              <TileLayer
                url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                eventHandlers={{
                  tileerror: () => setTilesUnavailable(true),
                  tileload: () => setTilesUnavailable(false),
                }}
              />
              {points.map((point) => (
                <Marker
                  key={point.pointId}
                  position={[point.lat, point.lng]}
                  icon={pointIcon}
                  title={`Collection point · ${point.name}`}
                >
                  <Popup>
                    <strong>{point.name}</strong>
                    <ul>
                      {point.items.map((item) => (
                        <li key={item.item}>
                          {item.qty} {item.item} available
                        </li>
                      ))}
                    </ul>
                  </Popup>
                </Marker>
              ))}
              {rankedShelters.map((shelter) => (
                <Marker
                  key={shelter.shelterId}
                  position={[shelter.lat, shelter.lng]}
                  icon={shelterIcon}
                  title={`Shelter · ${shelter.name}`}
                >
                  <Popup>
                    <strong>{shelter.name}</strong>
                    <ul>
                      {shelter.requests.map((request) => (
                        <li key={request.item}>
                          {request.unmet} {request.item} still needed
                        </li>
                      ))}
                    </ul>
                  </Popup>
                </Marker>
              ))}
            </MapContainer>
          </div>
          {tilesUnavailable && (
            <p className="muted" role="status">
              Map tiles are unavailable. The location list is still available below.
            </p>
          )}
          <div className="map-location-lists">
            <section className="entity-card stack" aria-label="Collection points">
              <h3>Collection points</h3>
              {points.length ? (
                <ul className="map-location-list">
                  {points.map((point) => (
                    <li key={point.pointId}>{point.name}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No collection points yet.</p>
              )}
            </section>
            <section className="entity-card stack" aria-label="Shelters">
              <h3>{origin ? "Closest shelters" : "Shelters"}</h3>
              {origin && <p className="muted">Straight-line distances from {origin.name}.</p>}
              {rankedShelters.length ? (
                <ul className="map-location-list">
                  {rankedShelters.map((shelter) => (
                    <li key={shelter.shelterId}>
                      {shelter.name}
                      {shelter.distanceKm !== undefined && (
                        <span className="badge">{shelter.distanceKm.toFixed(1)} km</span>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No shelters yet.</p>
              )}
            </section>
          </div>
        </>
      )}
      <p className="muted">Viewing as {session.name}.</p>
    </section>
  );
}
