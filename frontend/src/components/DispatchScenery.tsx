import type { CSSProperties } from "react";

const flakes = Array.from({ length: 34 }, (_, index) => {
  const depth = index % 4;
  const duration = 10 + ((index * 11) % 25) * 0.64 + depth;
  return {
    x: (index * 41 + 7) % 99,
    duration,
    phase: ((index * 23) % 41) / 41,
    size: depth === 0 ? 15 + ((index * 5) % 11) : 3 + ((index * 7) % 6),
    drift: (index % 2 ? -1 : 1) * (23 + ((index * 7) % 61)),
    angle: (index % 2 ? -1 : 1) * (88 + ((index * 17) % 126)),
    opacity: 0.34 + ((index * 5) % 7) * 0.083,
    crystal: depth === 0 || index % 7 === 0,
  };
});

const treeSnow = [
  { side: "west", duration: 21, delay: -17 },
  { side: "east", duration: 26, delay: -15 },
];

export function DispatchScenery({ paused }: { paused: boolean }) {
  return (
    <div className="dispatch-scenery" aria-hidden="true" data-paused={paused}>
      <div className="dispatch-landscape">
        {treeSnow.map(({ side, duration, delay }) => (
          <div
            key={side}
            className={`branch-release branch-release-${side}`}
            style={
              { "--release-cycle": `${duration}s`, "--release-start": `${delay}s` } as CSSProperties
            }
          >
            {[0, 1, 2, 3, 4, 5].map((part) => (
              <span
                key={part}
                className="branch-snow"
                style={
                  {
                    "--powder-x": `${(part - 2.5) * 7}px`,
                    "--powder-drift": `${(part - 2.1) * 19}px`,
                    "--powder-fall": `${54 + ((part * 23) % 73)}px`,
                    "--powder-size": `${4 + ((part * 9) % 10)}px`,
                    "--powder-stagger": `${part * 0.071}s`,
                  } as CSSProperties
                }
              />
            ))}
          </div>
        ))}
      </div>
      <div className="dispatch-snowfall">
        {flakes.map((flake, index) => (
          <span
            key={index}
            className={`dispatch-flake${flake.crystal ? " flake-crystal" : ""}`}
            style={
              {
                "--flake-x": `${flake.x}%`,
                "--flake-size": `${flake.size}px`,
                "--flake-duration": `${flake.duration}s`,
                "--flake-delay": `${-flake.duration * flake.phase}s`,
                "--flake-static-y": `${flake.phase * 95}%`,
                "--flake-drift": `${flake.drift}px`,
                "--flake-spin": `${flake.angle}deg`,
                "--flake-opacity": flake.opacity,
              } as CSSProperties
            }
          />
        ))}
      </div>
    </div>
  );
}
