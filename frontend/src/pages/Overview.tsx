import type { UserSession } from "../lib/session";

interface OverviewProps {
  session: UserSession;
}

export function Overview({ session }: OverviewProps) {
  return (
    <section>
      <h2>Overview</h2>
      <p>
        Signed in as {session.name} ({session.role}).
      </p>
      {/* TODO(person-c): Fetch GET /overview and render stock, shelter needs, claims, and activity feed. */}
      <p>TODO: Live overview dashboard (stock, shelter requests, active runs, activity feed).</p>
    </section>
  );
}
