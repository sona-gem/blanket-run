import { useEffect, useRef, useState } from "react";
import type { SceneControls } from "../winter/mountWinterScene";
import fallback from "../winter/winter-fallback.svg";

function systemPrefersStillness() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function WinterScene() {
  const host = useRef<HTMLDivElement>(null);
  const controls = useRef<SceneControls | null>(null);
  const [reducedMotion, setReducedMotion] = useState(systemPrefersStillness);
  const [paused, setPaused] = useState(false);
  const [ready, setReady] = useState(false);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    let active = true;
    // Give the role form its first paint before downloading the renderer.
    const timer = window.setTimeout(() => {
      void import("../winter/mountWinterScene")
        .then(({ mountWinterScene }) => {
          if (!active || !host.current) return;
          controls.current = mountWinterScene(host.current, systemPrefersStillness(), () => {
            if (active) setUnavailable(true);
          });
          if (controls.current) setReady(true);
          else setUnavailable(true);
        })
        .catch(() => {
          if (active) setUnavailable(true);
        });
    }, 150);
    return () => {
      active = false;
      window.clearTimeout(timer);
      controls.current?.dispose();
      controls.current = null;
    };
  }, []);

  useEffect(() => {
    controls.current?.setPaused(paused || reducedMotion);
  }, [paused, reducedMotion, ready]);

  const livingScene = ready && !unavailable;

  return (
    <div
      className={`winter-window${livingScene ? " winter-window-live" : ""}`}
      aria-label="Winter landscape"
    >
      <div className="winter-window-art" aria-hidden="true">
        <img className="winter-fallback" src={fallback} alt="" />
        <div className="winter-stage" ref={host} hidden={unavailable} />
      </div>
      {livingScene && !reducedMotion && (
        <button className="scene-toggle" type="button" onClick={() => setPaused(!paused)}>
          <span aria-hidden="true" className={paused ? "scene-play-icon" : "scene-pause-icon"} />
          {paused ? "Play scene" : "Pause scene"}
        </button>
      )}
    </div>
  );
}
