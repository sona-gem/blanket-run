import { useCallback, useMemo } from "react";
import { getRuns } from "../api/runs";
import type { VolunteerRun } from "../types";
import { useDiffFlags, type DiffFingerprints } from "./useDiffFlags";
import { usePollingData } from "./usePollingData";

export function useRuns(volunteer: string) {
  const load = useCallback(async () => (await getRuns(volunteer)).runs, [volunteer]);
  const polling = usePollingData<VolunteerRun[]>(volunteer, load);
  const fingerprints = useMemo<DiffFingerprints | null>(() => {
    if (!polling.data) return null;
    return new Map(
      polling.data.map((run) => [
        `run:${run.claim.claimId}`,
        `${run.claim.qty}:${run.request.version}:${run.request.remaining}`,
      ]),
    );
  }, [polling.data]);
  const diffFlags = useDiffFlags(fingerprints);

  return { ...polling, data: polling.data ?? [], diffFlags };
}
