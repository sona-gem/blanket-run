import type {
  AdjustClaimBody,
  ClaimResult,
  CreateClaimBody,
  DeliverClaimResult,
} from "../types";
import { apiFetch } from "./http";

export function createClaim(body: CreateClaimBody): Promise<ClaimResult> {
  return apiFetch<ClaimResult>("/claims", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function adjustClaim(claimId: string, body: AdjustClaimBody): Promise<ClaimResult> {
  return apiFetch<ClaimResult>(`/claims/${encodeURIComponent(claimId)}/adjust`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function deliverClaim(claimId: string): Promise<DeliverClaimResult> {
  return apiFetch<DeliverClaimResult>(`/claims/${encodeURIComponent(claimId)}/deliver`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function cancelClaim(claimId: string): Promise<ClaimResult> {
  return apiFetch<ClaimResult>(`/claims/${encodeURIComponent(claimId)}/cancel`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}
