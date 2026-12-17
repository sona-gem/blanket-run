import type { Role } from "../types";

const ROLE_KEY = "blanketrun.role";
const NAME_KEY = "blanketrun.name";
const VALID_ROLES: ReadonlySet<string> = new Set(["Coordinator", "Volunteer", "Shelter"]);

export interface UserSession {
  role: Role;
  name: string;
}

// Uses sessionStorage (not localStorage) so two browser windows can act as two volunteers.
export function getSession(): UserSession | null {
  try {
    const role = window.sessionStorage.getItem(ROLE_KEY);
    const name = window.sessionStorage.getItem(NAME_KEY)?.trim() ?? "";
    if (!role || !VALID_ROLES.has(role) || !name) {
      return null;
    }
    return { role: role as Role, name };
  } catch {
    return null;
  }
}

export function setSession(session: UserSession): UserSession {
  const trimmedName = session.name.trim();
  if (!trimmedName) {
    throw new Error("Name must not be empty");
  }
  window.sessionStorage.setItem(ROLE_KEY, session.role);
  window.sessionStorage.setItem(NAME_KEY, trimmedName);
  return { role: session.role, name: trimmedName };
}

export function clearSession(): void {
  try {
    window.sessionStorage.removeItem(ROLE_KEY);
    window.sessionStorage.removeItem(NAME_KEY);
  } catch {
    // Ignore storage errors in restricted contexts.
  }
}
