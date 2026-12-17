import { useEffect, useRef, useState } from "react";

export type DiffFingerprints = ReadonlyMap<string, string>;

export function useDiffFlags(fingerprints: DiffFingerprints | null): ReadonlySet<string> {
  const previousRef = useRef<DiffFingerprints | null>(null);
  const timersRef = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const [flags, setFlags] = useState<ReadonlySet<string>>(() => new Set());

  useEffect(() => {
    if (!fingerprints) {
      previousRef.current = null;
      for (const timer of timersRef.current.values()) clearTimeout(timer);
      timersRef.current.clear();
      setFlags(new Set());
      return;
    }
    const previous = previousRef.current;
    previousRef.current = new Map(fingerprints);
    if (!previous) return;

    const changed: string[] = [];
    for (const [key, value] of fingerprints) {
      if (previous.has(key) && previous.get(key) !== value) changed.push(key);
    }
    if (changed.length === 0) return;

    setFlags((current) => new Set([...current, ...changed]));
    for (const key of changed) {
      const existing = timersRef.current.get(key);
      if (existing !== undefined) clearTimeout(existing);
      const timer = setTimeout(() => {
        timersRef.current.delete(key);
        setFlags((current) => {
          const next = new Set(current);
          next.delete(key);
          return next;
        });
      }, 3000);
      timersRef.current.set(key, timer);
    }
  }, [fingerprints]);

  useEffect(
    () => () => {
      for (const timer of timersRef.current.values()) clearTimeout(timer);
      timersRef.current.clear();
    },
    [],
  );

  return flags;
}
