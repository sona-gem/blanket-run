import type { StockDeltaBody, StockResult } from "../types";
import { apiFetch } from "./http";

export function postStockDelta(
  pointId: string,
  item: string,
  body: StockDeltaBody,
): Promise<StockResult> {
  const path = `/stock/${encodeURIComponent(pointId)}/${encodeURIComponent(item)}/delta`;
  return apiFetch<StockResult>(path, {
    method: "POST",
    body: JSON.stringify(body),
  });
}
