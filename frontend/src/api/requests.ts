import type { PutRequestBody, RequestResult } from "../types";
import { apiFetch } from "./http";

export function putRequest(
  shelterId: string,
  item: string,
  body: PutRequestBody,
): Promise<RequestResult> {
  const path = `/requests/${encodeURIComponent(shelterId)}/${encodeURIComponent(item)}`;
  return apiFetch<RequestResult>(path, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}
