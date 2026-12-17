import type { RunsData } from "../types";
import { apiFetch } from "./http";

export function getRuns(volunteer: string): Promise<RunsData> {
  const query = new URLSearchParams({ volunteer });
  return apiFetch<RunsData>(`/runs?${query.toString()}`, { method: "GET" });
}
