import { useState } from "react";
import { deliverClaim } from "../api/claims";
import type { VolunteerRun } from "../types";

interface RunDeliveryActionProps {
  run: VolunteerRun;
  onResolved: () => void | Promise<void>;
}

export function RunDeliveryAction({ run, onResolved }: RunDeliveryActionProps) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function confirmDelivery() {
    setError("");
    setBusy(true);
    try {
      await deliverClaim(run.claim.claimId);
      setConfirming(false);
      await onResolved();
    } catch (reason) {
      setError(
        `Could not confirm delivery: ${reason instanceof Error ? reason.message : String(reason)} Check the run status and retry if needed.`,
      );
    } finally {
      setBusy(false);
    }
  }

  if (!confirming) {
    return (
      <button type="button" className="secondary" onClick={() => setConfirming(true)}>
        Mark delivered
      </button>
    );
  }

  return (
    <div className="inline-confirmation" role="group" aria-label="Confirm delivery">
      <p>
        Confirm that {run.claim.qty} {run.claim.item} reached {run.request.shelterName}.
      </p>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      <div className="button-row">
        <button type="button" disabled={busy} onClick={() => void confirmDelivery()}>
          {busy ? "Saving..." : "Confirm delivery"}
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={() => {
            setConfirming(false);
            setError("");
          }}
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
