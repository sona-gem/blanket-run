import type { UserSession } from "../lib/session";

interface MapViewProps {
  session: UserSession;
}

export function MapView({ session }: MapViewProps) {
  return (
    <section>
      <h2>Map</h2>
      <p>
        Viewing as: {session.name} ({session.role})
      </p>
      {/* TODO(person-c): Render Leaflet MapContainer + TileLayer + Markers via react-leaflet
          for drop-off Stock points and Shelter Requests from GET /overview. */}
      <p>TODO: Interactive Leaflet map of drop-off points and shelters.</p>
    </section>
  );
}
