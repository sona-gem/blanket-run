import type { OverviewData } from "../types";
import { apiFetch } from "./http";

export function getOverview(): Promise<OverviewData> {
  return apiFetch<OverviewData>("/overview", { method: "GET" });
}
