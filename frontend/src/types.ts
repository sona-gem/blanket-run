export type Role = "Coordinator" | "Volunteer" | "Shelter";

export type ScreenTab = "Overview" | "Volunteer" | "Shelter" | "Coordinator" | "Map";

export type ClaimStatus = "claimed" | "delivered" | "cancelled";

export type ErrorCode =
  | "STOCK_TOO_LOW"
  | "EXCEEDS_NEED"
  | "CLAIM_NOT_ACTIVE"
  | "CLAIM_CHANGED"
  | "CLAIM_NOT_FOUND"
  | "UNKNOWN_ITEM"
  | "INVALID_INPUT"
  | "RETRY_LATER"
  | "NOT_IMPLEMENTED"
  | "NOT_FOUND"
  | "METHOD_NOT_ALLOWED";

export interface Stock {
  pointId: string;
  item: string;
  qty: number;
  pointName: string;
  lat: number;
  lng: number;
}

export interface Request {
  shelterId: string;
  item: string;
  needed: number;
  fulfilled: number;
  remaining: number;
  version: number;
  shelterName: string;
  lat: number;
  lng: number;
  lastChange: string | null;
}

export interface Claim {
  claimId: string;
  pointId: string;
  item: string;
  originalQty: number;
  qty: number;
  shelterId: string;
  volunteer: string;
  requestVersion: number;
  status: ClaimStatus;
  createdAt: string;
}

export interface Activity {
  feed: string;
  sk: string;
  kind: string;
  text: string;
}

export interface NextOption {
  pointId: string;
  shelterId: string;
  item: string;
  qty: number;
}

export interface ApiSuccess<T> {
  ok: true;
  data: T;
}

export interface ApiFailure {
  ok: false;
  error: ErrorCode | string;
  message: string;
  nextOption?: NextOption | null;
  [key: string]: unknown;
}

export type ApiResponse<T> = ApiSuccess<T> | ApiFailure;

export interface OverviewData {
  stock: Stock[];
  requests: Request[];
  claims: Claim[];
  activity: Activity[];
}

export interface CreateClaimBody {
  claimId: string;
  pointId: string;
  item: string;
  qty: number;
  shelterId: string;
  volunteer: string;
}

export type AdjustClaimBody = { qty: number } | { keep: true };

export interface PutRequestBody {
  needed: number;
}

export interface StockDeltaBody {
  delta: number;
}

export interface ClaimResult {
  claim: Claim;
}

export interface RequestResult {
  request: Request;
}

export interface StockResult {
  stock: Stock;
}

export interface VolunteerRun {
  claim: Claim;
  changed: boolean;
  lastChange: string | null;
}

export interface RunsData {
  runs: VolunteerRun[];
}
