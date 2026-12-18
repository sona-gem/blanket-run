import { useState } from "react";
import { ApiError } from "../api/http";
import { postStockDelta } from "../api/stock";
import { useOverview } from "../hooks/useOverview";
import type { UserSession } from "../lib/session";

interface CoordinatorProps {
  session: UserSession;
}

interface PendingDelta {
  key: string;
  pointId: string;
  item: string;
  delta: number;
}

function stockKey(pointId: string, item: string): string {
  return `${pointId}:${item}`;
}

export function Coordinator({ session }: CoordinatorProps) {
  const { data, error, loading, refresh } = useOverview();
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [pending, setPending] = useState<PendingDelta | null>(null);
  const [saving, setSaving] = useState(false);

  if (!data && loading) {
    return (
      <section className="stack" aria-busy="true">
        <h2>Coordinator stock</h2>
        <div className="skeleton skeleton-line" />
        <div className="skeleton skeleton-line-short" />
      </section>
    );
  }
  if (!data && error) {
    return (
      <section className="stack">
        <h2>Coordinator stock</h2>
        <div className="banner banner-error" role="alert">
          Stock could not be loaded: {error.message}
        </div>
        <button type="button" onClick={() => void refresh()}>
          Retry
        </button>
      </section>
    );
  }
  if (!data) return null;

  const maxQtyByItem = new Map<string, number>();
  for (const point of data.points) {
    for (const stock of point.items) {
      maxQtyByItem.set(stock.item, Math.max(maxQtyByItem.get(stock.item) ?? 0, stock.qty));
    }
  }

  function chooseDelta(pointId: string, item: string, sign: 1 | -1) {
    const key = stockKey(pointId, item);
    const value = Number(quantities[key] ?? "1");
    if (!Number.isInteger(value) || value < 1) {
      setErrors((current) => ({ ...current, [key]: "Enter a whole number greater than zero." }));
      return;
    }
    setErrors((current) => ({ ...current, [key]: "" }));
    setPending({ key, pointId, item, delta: sign * value });
  }

  async function applyDelta() {
    if (!pending) return;
    setSaving(true);
    setErrors((current) => ({ ...current, [pending.key]: "" }));
    try {
      await postStockDelta(pending.pointId, pending.item, { delta: pending.delta });
      setQuantities((current) => ({ ...current, [pending.key]: "1" }));
      setPending(null);
      await refresh();
    } catch (reason) {
      const message =
        reason instanceof ApiError && reason.code === "STOCK_TOO_LOW"
          ? `Only ${String(reason.extra.available ?? "the reported number of")} ${pending.item} are available. Reduce the amount and try again.`
          : reason instanceof Error
            ? `${reason.message} No stock was changed; verify the amount and try again.`
            : `${String(reason)} No stock was changed; verify the amount and try again.`;
      setErrors((current) => ({ ...current, [pending.key]: message }));
      setPending(null);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="stack">
      <div className="page-heading">
        <div>
          <h2>Coordinator stock</h2>
          <p className="muted">Signed in as {session.name}.</p>
        </div>
      </div>
      {error && (
        <div className="banner banner-error" role="alert">
          Refresh failed: {error.message}
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Retry
          </button>
        </div>
      )}
      {data.points.length === 0 ? (
        <div className="empty-state">
          <h3>No collection points yet</h3>
          <p>Run the guarded seed command to add collection points, then refresh.</p>
          <button type="button" className="secondary" onClick={() => void refresh()}>
            Refresh stock
          </button>
        </div>
      ) : (
        <div className="card-list">
          {data.points.map((point) => (
            <article className="entity-card stack" key={point.pointId}>
              <h3>{point.name}</h3>
              {point.items.length === 0 ? (
                <p className="muted">
                  No stock is recorded here. Ask the coordinator to add this stock item.
                </p>
              ) : (
                <div className="stack">
                  {point.items.map((stock) => {
                    const key = stockKey(point.pointId, stock.item);
                    return (
                      <div className="stock-card stack" key={stock.item}>
                        <div className="stock-item">
                          <strong>{stock.item}</strong>
                          <progress
                            className="stock-meter"
                            value={stock.qty}
                            max={Math.max(1, maxQtyByItem.get(stock.item) ?? stock.qty)}
                            aria-label={`${stock.qty} ${stock.item} available at ${point.name}`}
                          />
                          <strong>{stock.qty}</strong>
                        </div>
                        <label className="field">
                          <span className="field-label">Quantity to change</span>
                          <input
                            type="number"
                            min={1}
                            step={1}
                            value={quantities[key] ?? "1"}
                            onChange={(event) => {
                              setQuantities((current) => ({
                                ...current,
                                [key]: event.target.value,
                              }));
                              setErrors((current) => ({ ...current, [key]: "" }));
                            }}
                            disabled={saving}
                          />
                        </label>
                        <div className="button-row">
                          <button
                            type="button"
                            disabled={saving}
                            onClick={() => chooseDelta(point.pointId, stock.item, 1)}
                          >
                            Add stock
                          </button>
                          <button
                            type="button"
                            className="secondary"
                            disabled={saving}
                            onClick={() => chooseDelta(point.pointId, stock.item, -1)}
                          >
                            Remove stock
                          </button>
                        </div>
                        {pending?.key === key && (
                          <div
                            className="inline-confirmation"
                            role="group"
                            aria-label="Confirm stock change"
                          >
                            <p>
                              {pending.delta > 0 ? "Add" : "Remove"} {Math.abs(pending.delta)}{" "}
                              {stock.item}
                              {pending.delta > 0 ? " at " : " from "}
                              {point.name}?
                            </p>
                            <div className="button-row">
                              <button
                                type="button"
                                disabled={saving}
                                onClick={() => void applyDelta()}
                              >
                                {saving ? "Saving..." : "Confirm change"}
                              </button>
                              <button
                                type="button"
                                className="secondary"
                                disabled={saving}
                                onClick={() => setPending(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}
                        {errors[key] && (
                          <p className="field-error" role="alert">
                            {errors[key]}
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
