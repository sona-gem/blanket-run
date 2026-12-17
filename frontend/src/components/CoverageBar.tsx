interface CoverageBarProps {
  needed: number;
  fulfilled: number;
  claimedOpen: number;
  overAllocatedBy: number;
  label: string;
}

export function CoverageBar({
  needed,
  fulfilled,
  claimedOpen,
  overAllocatedBy,
  label,
}: CoverageBarProps) {
  const total = Math.max(needed, 1);
  const deliveredFraction = Math.min(1, Math.max(0, fulfilled / total));
  const coveredFraction = Math.min(
    1,
    Math.max(deliveredFraction, (fulfilled + claimedOpen) / total),
  );
  return (
    <svg
      className="segment-bar"
      viewBox="0 0 100 20"
      preserveAspectRatio="none"
      role="img"
      aria-label={label}
    >
      <rect className="segment-needed" x="0" y="0" width="100" height="20" />
      <rect className="segment-covered" x="0" y="0" width={coveredFraction * 100} height="20" />
      <rect className="segment-delivered" x="0" y="0" width={deliveredFraction * 100} height="20" />
      {overAllocatedBy > 0 && <rect className="overflow-cap" x="98" y="0" width="2" height="20" />}
    </svg>
  );
}
