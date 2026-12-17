import type { UserSession } from "../lib/session";

interface VolunteerProps {
  session: UserSession;
}

export function Volunteer({ session }: VolunteerProps) {
  return (
    <section>
      <h2>Volunteer</h2>
      <p>Volunteer: {session.name}</p>
      {/* TODO(person-a): Claim stock with client-generated UUID claimId (POST /claims),
          handle 409 nextOption suggestions, show GET /runs?volunteer=..., highlight
          mid-route shelter changes (changed === true), and wire adjust/deliver/cancel. */}
      <p>TODO: Claim blanket runs, handle mid-route changes, and mark deliveries.</p>
    </section>
  );
}
