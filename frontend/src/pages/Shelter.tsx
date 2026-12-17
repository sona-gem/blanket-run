import type { UserSession } from "../lib/session";

interface ShelterProps {
  session: UserSession;
}

export function Shelter({ session }: ShelterProps) {
  return (
    <section>
      <h2>Shelter</h2>
      <p>Acting as: {session.name}</p>
      {/* TODO(person-b): List shelter requests and allow updating needed qty via PUT /requests/{shelterId}/{item}. */}
      <p>TODO: Update shelter item requests and notify active volunteers mid-route.</p>
    </section>
  );
}
