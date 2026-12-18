import { useEffect, useState, type FormEvent } from "react";
import { putRequest } from "../api/requests";
import { ApiError } from "../api/http";
import { CoverageBar } from "../components/CoverageBar";
import { useOverview } from "../hooks/useOverview";
import type { UserSession } from "../lib/session";

interface ShelterProps {
  session: UserSession;
}

function requestKey(shelterId: string, item: string): string {
  return `${shelterId}:${item}`;
}

export function Shelter({ session }: ShelterProps) {
  const { data, error, loading, refresh } = useOverview();
  const [shelterId, setShelterId] = useState("");
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState<ReadonlySet<string>>(() => new Set());
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<string | null>(null);

  useEffect(() => {
    if (!data?.shelters.length) return;
    if (!shelterId || !data.shelters.some((shelter) => shelter.shelterId === shelterId)) {
      setShelterId(data.shelters[0].shelterId);
    }
  }, [data, shelterId]);

  useEffect(() => {
    if (!data) return;
    setDrafts((current) => {
      const next = { ...current };
      for (const shelter of data.shelters) {
        for (const request of shelter.requests) {
          const key = requestKey(shelter.shelterId, request.item);
          if (!dirty.has(key)) next[key] = String(request.needed);
        }
      }
      return next;
    });
  }, [data, dirty]);

  if (!data && loading) {
    return (
      <section className="stack" aria-busy="true">
        <h2>Shelter requests</h2>
        <div className="skeleton skeleton-line" />
        <div className="skeleton skeleton-line-short" />
      </section>
    );
  }
  if (!data && error) {
    return (
      <section className="stack">
        <h2>Shelter requests</h2>
        <div className="banner banner-error" role="alert">
          Requests could not be loaded: {error.message}
        </div>
        <button type="button" onClick={() => void refresh()}>
          Retry
        </button>
      </section>
    );
  }
  if (!data) return null;

  const shelter = data.shelters.find((entry) => entry.shelterId === shelterId);
  const incoming = data.claims.filter(
    (claim) => claim.shelterId === shelterId && claim.status === "claimed",
  );

  async function saveRequest(event: FormEvent<HTMLFormElement>, item: string, fulfilled: number) {
    event.preventDefault();
    const key = requestKey(shelterId, item);
    const value = Number(drafts[key]);
    if (!Number.isInteger(value) || value < Math.max(1, fulfilled)) {
      setErrors((current) => ({
        ...current,
        [key]: `Enter a whole number of at least ${Math.max(1, fulfilled)}.`,
      }));
      return;
    }
    setErrors((current) => ({ ...current, [key]: "" }));
    setSaving(key);
    try {
      await putRequest(shelterId, item, { needed: value });
      await refresh();
      setDrafts((current) => ({ ...current, [key]: String(value) }));
      setDirty((current) => {
        const next = new Set(current);
        next.delete(key);
        return next;
      });
    } catch (reason) {
      const message =
        reason instanceof ApiError && reason.code === "INVALID_INPUT"
          ? `Needed quantity cannot be below the number already delivered. Enter at least ${Math.max(1, fulfilled)} and save again.`
          : `${reason instanceof Error ? reason.message : String(reason)} Your draft is unchanged; review it and save again.`;
      setErrors((current) => ({ ...current, [key]: message }));
    } finally {
      setSaving(null);
    }
  }

  return (
    <section className="stack">
      <div className="page-heading">
        <div>
          <h2>Shelter requests</h2>
          <p className="muted">Signed in as {session.name}.</p>
        </div>
        <label className="field nearest-picker">
          <span className="field-label">Shelter</span>
          <select
            value={shelterId}
            onChange={(event) => setShelterId(event.target.value)}
            disabled={data.shelters.length === 0}
          >
            {data.shelters.map((entry) => (
              <option key={entry.shelterId} value={entry.shelterId}>
                {entry.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && (
        <div className="banner banner-error" role="alert">
          Refresh failed: {error.message}
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Retry
          </button>
        </div>
      )}
      {!shelter ? (
        <div className="empty-state">
          <h3>No shelter requests found</h3>
          <p>Ask a coordinator to add this shelter's requests, then refresh.</p>
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Refresh requests
          </button>
        </div>
      ) : (
        <>
          <section className="stack" aria-labelledby="request-list-heading">
            <h3 id="request-list-heading">Requests for {shelter.name}</h3>
            {shelter.requests.length === 0 ? (
              <div className="empty-state">
                <p>No requests are listed for this shelter. Ask a coordinator to add them.</p>
                <button type="button" className="secondary" onClick={() => void refresh()}>
                  Refresh requests
                </button>
              </div>
            ) : (
              shelter.requests.map((request) => {
                const key = requestKey(shelter.shelterId, request.item);
                const isSaving = saving === key;
                const coverage =
                  request.needed > 0
                    ? Math.max(
                        0,
                        Math.min(
                          100,
                          ((request.fulfilled + request.claimedOpen) / request.needed) * 100,
                        ),
                      )
                    : 0;
                return (
                  <article
                    className={`request-card thermal-row coverage-${Math.round(coverage)}`}
                    key={request.item}
                  >
                    <div className="card-heading">
                      <h4>{request.item}</h4>
                      <strong>Needed {request.needed}</strong>
                    </div>
                    <CoverageBar
                      needed={request.needed}
                      fulfilled={request.fulfilled}
                      claimedOpen={request.claimedOpen}
                      overAllocatedBy={request.overAllocatedBy}
                      label={`${request.item}: ${request.fulfilled} delivered, ${request.claimedOpen} claimed, ${request.unmet} still needed`}
                    />
                    <ul className="request-facts">
                      <li>{request.fulfilled} delivered</li>
                      <li>{request.claimedOpen} claimed</li>
                      <li>{request.unmet} still needed</li>
                    </ul>
                    {request.overAllocatedBy > 0 && (
                      <p className="status-chip status-urgent">
                        Over-allocated by {request.overAllocatedBy}
                      </p>
                    )}
                    <form
                      className="inline-form request-edit"
                      onSubmit={(event) => void saveRequest(event, request.item, request.fulfilled)}
                    >
                      <label className="field">
                        <span className="field-label">Update needed</span>
                        <input
                          type="number"
                          min={Math.max(1, request.fulfilled)}
                          step={1}
                          value={drafts[key] ?? String(request.needed)}
                          onChange={(event) => {
                            const value = event.target.value;
                            setDrafts((current) => ({ ...current, [key]: value }));
                            setDirty((current) => new Set([...current, key]));
                            setErrors((current) => ({ ...current, [key]: "" }));
                          }}
                          aria-describedby={
                            errors[key] ? `request-error-${request.item}` : undefined
                          }
                          disabled={isSaving}
                        />
                      </label>
                      <button
                        type="submit"
                        disabled={isSaving}
                        className={isSaving ? "btn-loading" : ""}
                      >
                        Save request
                      </button>
                    </form>
                    {errors[key] && (
                      <p id={`request-error-${request.item}`} className="field-error" role="alert">
                        {errors[key]}
                      </p>
                    )}
                  </article>
                );
              })
            )}
          </section>

          <section className="stack" aria-labelledby="incoming-heading">
            <h3 id="incoming-heading">Incoming claims</h3>
            {incoming.length === 0 ? (
              <div className="empty-state">
                <p>
                  No volunteers are currently on the way. A volunteer can claim available stock.
                </p>
                <button type="button" className="secondary" onClick={() => void refresh()}>
                  Refresh incoming claims
                </button>
              </div>
            ) : (
              <ul className="claim-list">
                {incoming.map((claim) => (
                  <li className="claim-item" key={claim.claimId}>
                    <span>
                      <strong>
                        {claim.qty} {claim.item}
                      </strong>{" "}
                      from {claim.volunteer}
                    </span>
                    <span className="status-chip status-reserved">Claimed</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </section>
  );
}
