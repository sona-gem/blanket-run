import { useState } from "react";
import { adjustClaim } from "../api/claims";
import { ApiError } from "../api/http";
import type { VolunteerRun } from "../types";

interface RunChangeBannerProps {
  run: VolunteerRun;
  onResolved: () => void | Promise<void>;
}

export function RunChangeBanner({ run, onResolved }: RunChangeBannerProps) {
  const [qty, setQty] = useState(() => {
    if (run.overAllocatedBy > 0) {
      return String(Math.max(1, Math.min(run.maxAdjustQty, run.claim.qty - run.overAllocatedBy)));
    }
    return String(Math.max(1, Math.min(run.claim.qty, run.maxAdjustQty)));
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!run.changed) return null;
  const change = run.lastChange ?? run.request.lastChange;

  async function resolve(keep: boolean) {
    setError("");
    if (!keep) {
      const parsed = Number(qty);
      if (!Number.isInteger(parsed) || parsed < 1 || parsed > run.maxAdjustQty) {
        setError(`Enter a whole number from 1 to ${run.maxAdjustQty}.`);
        return;
      }
    }
    setBusy(true);
    try {
      await adjustClaim(run.claim.claimId, keep ? { keep: true } : { qty: Number(qty) });
      await onResolved();
    } catch (reason) {
      if (reason instanceof ApiError && reason.code === "STOCK_TOO_LOW") {
        const available = reason.extra.available;
        setError(
          typeof available === "number"
            ? `Only ${available} units are available. The quantity is unchanged; adjust it and try again.`
            : `${reason.message} The quantity is unchanged; adjust it and try again.`,
        );
      } else if (reason instanceof ApiError && reason.code === "EXCEEDS_NEED") {
        const remaining = reason.extra.remaining;
        setError(
          typeof remaining === "number"
            ? `Only ${remaining} units are still needed. The quantity is unchanged; adjust it and try again.`
            : `${reason.message} The quantity is unchanged; adjust it and try again.`,
        );
      } else {
        setError(
          `${reason instanceof Error ? reason.message : String(reason)} The quantity is unchanged; retry when ready.`,
        );
      }
    } finally {
      setBusy(false);
    }
  }

  const requestSummary = change
    ? `from ${change.from} to ${change.to}`
    : `from ${run.claim.qty} to ${run.request.needed}`;

  return (
    <aside className="change-banner" aria-labelledby={`change-${run.claim.claimId}`}>
      <span className="change-icon" aria-hidden="true">
        !
      </span>
      <div className="stack">
        <h3 id={`change-${run.claim.claimId}`}>
          {run.request.shelterName} changed its request for {run.claim.item} {requestSummary}.
        </h3>
        {run.overAllocatedBy > 0 && (
          <p>
            The shelter now needs less than is claimed. Reduce this run by up to{" "}
            {run.overAllocatedBy} {run.claim.item}.
          </p>
        )}
        {error && (
          <p id={`change-error-${run.claim.claimId}`} className="field-error" role="alert">
            {error}
          </p>
        )}
        <form
          className="inline-form"
          onSubmit={(event) => {
            event.preventDefault();
            void resolve(false);
          }}
        >
          <label className="field run-quantity">
            <span className="field-label">Adjust quantity</span>
            <input
              type="number"
              min={1}
              max={run.maxAdjustQty}
              step={1}
              value={qty}
              onChange={(event) => setQty(event.target.value)}
              aria-describedby={error ? `change-error-${run.claim.claimId}` : undefined}
              disabled={busy}
            />
            <span className="field-hint">From 1 to {run.maxAdjustQty}</span>
          </label>
          <div className="button-row">
            <button type="submit" disabled={busy} className={busy ? "btn-loading" : ""}>
              Adjust
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => void resolve(true)}
            >
              Keep
            </button>
          </div>
        </form>
      </div>
    </aside>
  );
}
