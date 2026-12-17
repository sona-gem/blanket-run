import { useCallback, useMemo } from "react";
import { getOverview } from "../api/overview";
import type { OverviewData } from "../types";
import { useDiffFlags, type DiffFingerprints } from "./useDiffFlags";
import { usePollingData } from "./usePollingData";

export function useOverview(from?: string) {
  const load = useCallback(() => getOverview(from), [from]);
  const polling = usePollingData<OverviewData>(from ?? "", load);
  const fingerprints = useMemo<DiffFingerprints | null>(() => {
    if (!polling.data) return null;
    const result = new Map<string, string>();
    for (const shelter of polling.data.shelters) {
      for (const request of shelter.requests) {
        result.set(
          `request:${shelter.shelterId}:${request.item}`,
          `${request.needed}:${request.fulfilled}:${request.remaining}:${request.version}`,
        );
      }
    }
    const blankets = polling.data.requests.filter((request) => request.item === "blankets");
    const delivered = blankets.reduce((total, request) => total + request.fulfilled, 0);
    const onWay = blankets.reduce((total, request) => total + (request.claimedOpen ?? 0), 0);
    result.set("blanket-summary", `${delivered}:${onWay}`);
    return result;
  }, [polling.data]);
  const diffFlags = useDiffFlags(fingerprints);

  return { ...polling, diffFlags };
}
