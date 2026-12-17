import type { UserSession } from "../lib/session";

interface CoordinatorProps {
  session: UserSession;
}

export function Coordinator({ session }: CoordinatorProps) {
  return (
    <section>
      <h2>Coordinator</h2>
      <p>Coordinator: {session.name}</p>
      {/* TODO(person-c): Record donation/correction stock deltas via POST /stock/{pointId}/{item}/delta
          and inspect active claims and recent activity. */}
      <p>TODO: Adjust drop-off point stock and monitor active deliveries.</p>
    </section>
  );
}
