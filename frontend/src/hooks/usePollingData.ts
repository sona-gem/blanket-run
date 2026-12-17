import { useCallback, useEffect, useRef, useState } from "react";

export interface PollingState<T> {
  data: T | undefined;
  error: Error | null;
  loading: boolean;
  refresh: () => Promise<void>;
}

export function usePollingData<T>(key: string, load: () => Promise<T>): PollingState<T> {
  const loadRef = useRef(load);
  const requestIdRef = useRef(0);
  const hasLoadedRef = useRef(false);
  const [data, setData] = useState<T>();
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);

  loadRef.current = load;

  const refresh = useCallback(async () => {
    const requestId = ++requestIdRef.current;
    if (!hasLoadedRef.current) setLoading(true);
    setError(null);
    try {
      const result = await loadRef.current();
      if (requestId === requestIdRef.current) {
        hasLoadedRef.current = true;
        setData(result);
        setLoading(false);
      }
    } catch (reason) {
      if (requestId === requestIdRef.current) {
        setError(reason instanceof Error ? reason : new Error(String(reason)));
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    requestIdRef.current += 1;
    hasLoadedRef.current = false;
    setData(undefined);
    setError(null);
    setLoading(true);

    let interval: ReturnType<typeof setInterval> | undefined;
    const stop = () => {
      if (interval !== undefined) {
        clearInterval(interval);
        interval = undefined;
      }
    };
    const start = () => {
      if (interval === undefined) {
        interval = setInterval(() => {
          if (document.visibilityState === "visible") void refresh();
        }, 5000);
      }
    };
    const onVisibilityChange = () => {
      if (document.visibilityState === "hidden") {
        requestIdRef.current += 1;
        stop();
      } else {
        void refresh();
        start();
      }
    };

    void refresh();
    if (document.visibilityState !== "hidden") start();
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVisibilityChange);
      requestIdRef.current += 1;
    };
  }, [key, refresh]);

  return { data, error, loading, refresh };
}
