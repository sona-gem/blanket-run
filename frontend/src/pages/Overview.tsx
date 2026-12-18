import { useState } from "react";
import type { UserSession } from "../lib/session";
import { useOverview } from "../hooks/useOverview";
import { CoverageBar } from "../components/CoverageBar";
import type { ClaimStatus } from "../types";

interface OverviewProps {
  session: UserSession;
}

function statusClass(status: ClaimStatus): string {
  if (status === "delivered") return "status-chip status-delivered";
  if (status === "cancelled") return "status-chip status-urgent";
  return "status-chip status-reserved";
}

function statusLabel(status: ClaimStatus): string {
  return status === "claimed" ? "Claimed" : status === "delivered" ? "Delivered" : "Cancelled";
}

export function Overview({ session }: OverviewProps) {
  const [from, setFrom] = useState("");
  const { data, error, loading, refresh, diffFlags } = useOverview(from || undefined);

  if (!data && loading) {
    return (
      <section className="stack" aria-busy="true" aria-label="Loading overview">
        <h2>Overview</h2>
        <div className="skeleton skeleton-line" />
        <div className="skeleton skeleton-line-short" />
        <div className="skeleton skeleton-line" />
      </section>
    );
  }

  if (!data && error) {
    return (
      <section className="stack">
        <h2>Overview</h2>
        <div className="banner banner-error" role="alert">
          <p>Overview could not be loaded: {error.message}</p>
        </div>
        <button type="button" onClick={() => void refresh()}>
          Retry
        </button>
      </section>
    );
  }

  if (!data) return null;

  const blankets = data.requests.filter((request) => request.item === "blankets");
  const blanketNeed = blankets.reduce((total, request) => total + request.needed, 0);
  const blanketDelivered = blankets.reduce((total, request) => total + request.fulfilled, 0);
  const blanketOpen = blankets.reduce((total, request) => total + (request.claimedOpen ?? 0), 0);
  const blanketCount = Math.max(0, Math.min(blanketNeed, blanketDelivered + blanketOpen));
  const blanketCoverage = blanketNeed > 0 ? Math.round((blanketCount / blanketNeed) * 100) : 0;
  const maxQtyByItem = new Map<string, number>();
  for (const point of data.points) {
    for (const item of point.items) {
      maxQtyByItem.set(item.item, Math.max(maxQtyByItem.get(item.item) ?? 0, item.qty));
    }
  }
  const hasData = data.points.length > 0 || data.shelters.length > 0 || data.claims.length > 0;

  return (
    <section className="stack">
      <div className="page-heading">
        <div>
          <h2>Overview</h2>
          <p className="muted">Live dispatch view for {session.name}.</p>
        </div>
        <label className="field nearest-picker">
          <span className="field-label">Nearest to</span>
          <select value={from} onChange={(event) => setFrom(event.target.value)}>
            <option value="">All locations</option>
            {data.points.map((point) => (
              <option key={point.pointId} value={point.pointId}>
                {point.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          <p>Refresh failed: {error.message}</p>
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Retry
          </button>
        </div>
      )}

      {blanketNeed > 0 && (
        <div className={`thermal-row coverage-${blanketCoverage} dispatch-summary`}>
          <p className="delivery-summary">
            <span className={diffFlags.has("blanket-summary") ? "num-changed" : undefined}>
              {blanketCount} of {blanketNeed}
            </span>{" "}
            blankets delivered or on the way
          </p>
          <p>{blanketNeed - blanketCount} still needed</p>
        </div>
      )}

      {!hasData ? (
        <div className="empty-state">
          <h3>No dispatch records yet</h3>
          <p>Ask a coordinator to seed collection-point stock and shelter requests.</p>
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Refresh overview
          </button>
        </div>
      ) : (
        <>
          <section className="stack" aria-labelledby="points-heading">
            <h3 id="points-heading">Collection points</h3>
            {data.points.length === 0 ? (
              <div className="empty-state">
                <p>No collection-point stock is recorded. Ask a coordinator to add it.</p>
                <button type="button" className="secondary" onClick={() => void refresh()}>
                  Refresh overview
                </button>
              </div>
            ) : (
              <div className="card-list">
                {data.points.map((point) => (
                  <article className="entity-card stack" key={point.pointId}>
                    <div className="card-heading">
                      <h4>{point.name}</h4>
                      {point.distanceKm !== undefined && (
                        <span className="badge">{point.distanceKm.toFixed(1)} km</span>
                      )}
                    </div>
                    <ul className="item-list">
                      {point.items.map((item) => (
                        <li className="stock-item" key={item.item}>
                          <span>{item.item}</span>
                          <progress
                            className="stock-meter"
                            value={item.qty}
                            max={Math.max(1, maxQtyByItem.get(item.item) ?? item.qty)}
                            aria-label={`${item.qty} ${item.item} at ${point.name}`}
                          />
                          <strong>{item.qty}</strong>
                        </li>
                      ))}
                    </ul>
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="stack" aria-labelledby="shelters-heading">
            <h3 id="shelters-heading">Shelter requests</h3>
            {data.shelters.length === 0 ? (
              <div className="empty-state">
                <p>No shelter requests are recorded. Ask a coordinator to add them.</p>
                <button type="button" className="secondary" onClick={() => void refresh()}>
                  Refresh overview
                </button>
              </div>
            ) : (
              <div className="card-list">
                {data.shelters.map((shelter) => (
                  <article className="entity-card stack" key={shelter.shelterId}>
                    <div className="card-heading">
                      <h4>{shelter.name}</h4>
                      {shelter.distanceKm !== undefined && (
                        <span className="badge">{shelter.distanceKm.toFixed(1)} km</span>
                      )}
                    </div>
                    {shelter.requests.map((request) => {
                      const flag = `request:${shelter.shelterId}:${request.item}`;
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
                        <div
                          className={`request-row thermal-row coverage-${Math.round(coverage)}${diffFlags.has(flag) ? " alt-strip" : ""}`}
                          key={request.item}
                        >
                          <div className="card-heading">
                            <strong>{request.item}</strong>
                            <span className="muted">Needed {request.needed}</span>
                          </div>
                          <CoverageBar
                            needed={request.needed}
                            fulfilled={request.fulfilled}
                            claimedOpen={request.claimedOpen}
                            overAllocatedBy={request.overAllocatedBy}
                            label={`${request.item}: ${request.fulfilled} delivered, ${request.claimedOpen} claimed, ${request.unmet} still needed`}
                          />
                          <p className="request-numbers">
                            <span className={diffFlags.has(flag) ? "num-changed" : undefined}>
                              {request.fulfilled} delivered · {request.claimedOpen} claimed ·{" "}
                              {request.unmet} still needed
                            </span>
                            {request.overAllocatedBy > 0 && (
                              <span className="status-chip status-urgent">
                                Over-allocated by {request.overAllocatedBy}
                              </span>
                            )}
                          </p>
                        </div>
                      );
                    })}
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="stack" aria-labelledby="claims-heading">
            <h3 id="claims-heading">Recent claims</h3>
            {data.claims.length === 0 ? (
              <p className="muted">
                No claims have been made yet. A volunteer can claim available stock.
              </p>
            ) : (
              <ul className="claim-list">
                {data.claims.slice(0, 10).map((claim) => (
                  <li className="claim-item" key={claim.claimId}>
                    <div className="stack stack-tight">
                      <strong>
                        {claim.qty} {claim.item} · {claim.shelterId}
                      </strong>
                      <span className="muted">
                        Collected at {claim.pointId} · {claim.volunteer}
                      </span>
                    </div>
                    <span className={statusClass(claim.status)}>{statusLabel(claim.status)}</span>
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
