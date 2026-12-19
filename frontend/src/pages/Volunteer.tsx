import { useRef, useState, type FormEvent } from "react";
import { latLng } from "leaflet";
import { cancelClaim, createClaim } from "../api/claims";
import { ApiError } from "../api/http";
import { RunChangeBanner } from "../components/RunChangeBanner";
import { RunDeliveryAction } from "../components/RunDeliveryAction";
import { useOverview } from "../hooks/useOverview";
import { useRuns } from "../hooks/useRuns";
import type { UserSession } from "../lib/session";
import type { CreateClaimBody, NextOption, VolunteerRun } from "../types";

function readNextOption(value: unknown): NextOption | undefined {
  if (!value || typeof value !== "object") return;
  const option = value as Partial<NextOption>;
  if (
    typeof option.pointId === "string" &&
    typeof option.shelterId === "string" &&
    typeof option.item === "string" &&
    typeof option.qty === "number" &&
    Number.isSafeInteger(option.qty) &&
    option.qty > 0
  ) {
    return {
      pointId: option.pointId,
      shelterId: option.shelterId,
      item: option.item,
      qty: option.qty,
    };
  }
}

function VolunteerRunCard({
  run,
  pointName,
  onResolved,
}: {
  run: VolunteerRun;
  pointName: string;
  onResolved: (confirmation?: string) => Promise<void>;
}) {
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const { claim, request } = run;

  async function cancel() {
    setSaving(true);
    setError("");
    try {
      await cancelClaim(claim.claimId);
      setConfirmCancel(false);
      await onResolved(`Pickup cancelled. Reserved stock was released at ${pointName}.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to cancel this pickup.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="entity-card stack">
      <div className="card-heading">
        <h4>
          {claim.qty} {claim.item} for {request.shelterName}
        </h4>
        <span className="status-chip status-reserved">Claimed</span>
      </div>
      <p className="muted">Pickup from {pointName}</p>
      {claim.status === "claimed" && (
        <>
          <RunChangeBanner key={request.version} run={run} onResolved={onResolved} />
          {confirmCancel ? (
            <div className="inline-confirmation" role="group" aria-label="Confirm cancellation">
              <p>
                Cancel this pickup and return {claim.qty} {claim.item} to {pointName}?
              </p>
              {error && (
                <p className="field-error" role="alert">
                  {error}
                </p>
              )}
              <div className="button-row">
                <button type="button" disabled={saving} onClick={() => void cancel()}>
                  Confirm cancellation
                </button>
                <button
                  type="button"
                  className="secondary"
                  disabled={saving}
                  onClick={() => setConfirmCancel(false)}
                >
                  Keep pickup
                </button>
              </div>
            </div>
          ) : (
            <div className="button-row">
              <RunDeliveryAction
                run={run}
                onResolved={() => onResolved(`Delivery confirmed for ${request.shelterName}.`)}
              />
              <button
                type="button"
                className="secondary"
                onClick={() => {
                  setError("");
                  setConfirmCancel(true);
                }}
              >
                Cancel pickup
              </button>
            </div>
          )}
        </>
      )}
    </article>
  );
}

export function Volunteer({ session }: { session: UserSession }) {
  const overview = useOverview();
  const runs = useRuns(session.name);
  const [pointId, setPointId] = useState("");
  const [item, setItem] = useState("");
  const [shelterId, setShelterId] = useState("");
  const [qty, setQty] = useState("1");
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState("");
  const [runConfirmation, setRunConfirmation] = useState("");
  const [failure, setFailure] = useState("");
  const [option, setOption] = useState<NextOption>();
  const attempt = useRef<{ key: string; claimId: string }>();

  const points = overview.data?.points ?? [];
  const point = points.find((row) => row.pointId === pointId) ?? points[0];
  const items = point?.items ?? [];
  const stock =
    items.find((row) => row.item === item) ?? items.find((row) => row.qty > 0) ?? items[0];
  const shelters = (overview.data?.shelters ?? [])
    .flatMap((shelter) => {
      const request = shelter.requests.find((row) => row.item === stock?.item);
      if (!point || !request) return [];
      const km = latLng(point.lat, point.lng).distanceTo(latLng(shelter.lat, shelter.lng)) / 1000;
      return [{ ...shelter, km, unmet: request.unmet }];
    })
    .sort((a, b) => a.km - b.km);
  const shelter =
    shelters.find((row) => row.shelterId === shelterId) ??
    shelters.find((row) => row.unmet > 0) ??
    shelters[0];

  async function refresh() {
    await Promise.all([overview.refresh(), runs.refresh()]);
  }

  async function resolveRun(confirmation = "") {
    setMessage("");
    setRunConfirmation(confirmation);
    await refresh();
  }

  async function claim(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending || !point || !stock || !shelter) return;
    setFailure("");
    setMessage("");
    setOption(undefined);
    setRunConfirmation("");
    const amount = Number(qty);
    if (!Number.isSafeInteger(amount) || amount < 1) {
      setFailure("Enter a positive whole quantity.");
      return;
    }
    const selection: Omit<CreateClaimBody, "claimId"> = {
      pointId: point.pointId,
      shelterId: shelter.shelterId,
      item: stock.item,
      qty: amount,
      volunteer: session.name,
    };
    const key = JSON.stringify(selection);
    if (attempt.current?.key !== key) {
      attempt.current = { key, claimId: crypto.randomUUID() };
    }
    setPending(true);
    try {
      await createClaim({ ...selection, claimId: attempt.current.claimId });
      attempt.current = undefined;
      setMessage(`Pickup claimed for ${shelter.name}. It’s listed under My runs.`);
      await refresh();
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 409) {
        attempt.current = undefined;
        const next = readNextOption(reason.extra.nextOption);
        setOption(next);
        setFailure(
          next
            ? reason.message
            : `${reason.message}. No alternative pickup is currently available.`,
        );
        await overview.refresh();
      } else {
        setFailure(
          reason instanceof Error
            ? reason.message
            : "Could not confirm the pickup. Retry the same selection.",
        );
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="stack">
      <div className="page-heading">
        <div>
          <h2>Volunteer pickups</h2>
          <p className="muted">Choose available stock and a shelter that needs it.</p>
        </div>
      </div>
      {overview.loading && <p role="status">Loading available pickups…</p>}
      {overview.error && (
        <div className="banner banner-error" role="alert">
          <p>Could not load pickups: {overview.error.message}</p>
          <button type="button" className="secondary" onClick={() => void overview.refresh()}>
            Retry pickups
          </button>
        </div>
      )}
      <section className="entity-card stack" aria-label="Available pickups">
        <h3>Available pickups</h3>
        {point && stock ? (
          <form className="stack" onSubmit={(event) => void claim(event)}>
            <label className="field">
              <span className="field-label">Collection point</span>
              <select
                value={point.pointId}
                disabled={pending}
                onChange={(event) => {
                  setPointId(event.target.value);
                  setItem("");
                  setShelterId("");
                }}
              >
                {points.map((row) => (
                  <option key={row.pointId} value={row.pointId}>
                    {row.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Item</span>
              <select
                value={stock.item}
                disabled={pending}
                onChange={(event) => {
                  setItem(event.target.value);
                  setShelterId("");
                }}
              >
                {items.map((row) => (
                  <option key={row.item} value={row.item}>
                    {row.item} ({row.qty} available)
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Shelter, nearest first</span>
              <select
                value={shelter?.shelterId ?? ""}
                disabled={pending || !shelter}
                onChange={(event) => setShelterId(event.target.value)}
              >
                {!shelter && <option value="">No shelter requests for this item</option>}
                {shelters.map((row) => (
                  <option key={row.shelterId} value={row.shelterId}>
                    {row.name} · {row.km.toFixed(1)} km · {row.unmet} still needed
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Quantity to claim</span>
              <input
                type="number"
                min="1"
                step="1"
                required
                value={qty}
                disabled={pending}
                onChange={(event) => setQty(event.target.value)}
              />
            </label>
            <button type="submit" disabled={pending || !shelter || !stock.qty || !shelter.unmet}>
              {pending ? "Claiming…" : "Claim pickup"}
            </button>
            {shelter && (!stock.qty || !shelter.unmet) && (
              <p className="muted">
                Choose a location with available stock and an open shelter request.
              </p>
            )}
          </form>
        ) : (
          !overview.loading && <p className="muted">No pickup stock is available yet.</p>
        )}
        {message && (
          <p className="banner banner-warning" role="status">
            {message}
          </p>
        )}
        {failure && (
          <p role="alert" className="banner banner-error">
            {failure}
          </p>
        )}
        {option && (
          <div className="inline-confirmation alt-strip">
            <p>
              Try {option.qty} {option.item} from{" "}
              {points.find((row) => row.pointId === option.pointId)?.name ?? option.pointId}
              {" for "}
              {overview.data?.shelters.find((row) => row.shelterId === option.shelterId)?.name ??
                option.shelterId}
              .
            </p>
            <button
              type="button"
              className="secondary"
              disabled={pending}
              onClick={() => {
                setPointId(option.pointId);
                setItem(option.item);
                setShelterId(option.shelterId);
                setQty(String(option.qty));
                setOption(undefined);
                setFailure("");
              }}
            >
              Use suggested pickup
            </button>
          </div>
        )}
      </section>
      <section className="stack" aria-label="My runs">
        <div>
          <h3>My runs</h3>
          <div role="status">
            {runConfirmation && <p className="banner banner-info">{runConfirmation}</p>}
          </div>
        </div>
        {runs.loading && <p role="status">Loading your runs…</p>}
        {runs.error && (
          <div className="banner banner-error" role="alert">
            <p>Could not load runs: {runs.error.message}</p>
            <button type="button" className="secondary" onClick={() => void runs.refresh()}>
              Retry runs
            </button>
          </div>
        )}
        {!runs.loading && !runs.error && runs.data.length === 0 && (
          <div className="empty-state">
            <p>
              <strong>No active pickups.</strong> Claim an available pickup to start a run.
            </p>
          </div>
        )}
        {runs.data.map((run) => (
          <VolunteerRunCard
            key={run.claim.claimId}
            run={run}
            pointName={
              points.find((row) => row.pointId === run.claim.pointId)?.name ?? run.claim.pointId
            }
            onResolved={resolveRun}
          />
        ))}
      </section>
    </section>
  );
}
