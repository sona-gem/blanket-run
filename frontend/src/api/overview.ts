import type { OverviewData } from "../types";
import { apiFetch } from "./http";

export function getOverview(from?: string): Promise<OverviewData> {
  const query = from ? `?${new URLSearchParams({ from }).toString()}` : "";
  return apiFetch<OverviewData>(`/overview${query}`, { method: "GET" });
}
