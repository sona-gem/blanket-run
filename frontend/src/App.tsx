import { useState, type FormEvent } from "react";
import { clearSession, getSession, setSession, type UserSession } from "./lib/session";
import { DispatchScenery } from "./components/DispatchScenery";
import { WinterScene } from "./components/WinterScene";
import { Coordinator } from "./pages/Coordinator";
import { MapView } from "./pages/MapView";
import { Overview } from "./pages/Overview";
import { Shelter } from "./pages/Shelter";
import { Volunteer } from "./pages/Volunteer";
import type { Role, ScreenTab } from "./types";
import "./styles/winter-experience.css";
import "./styles/dispatch-scenery.css";

const ROLES: Role[] = ["Coordinator", "Volunteer", "Shelter"];
const TABS: ScreenTab[] = ["Overview", "Volunteer", "Shelter", "Coordinator", "Map"];

function defaultTabForRole(role: Role): ScreenTab {
  if (role === "Volunteer") return "Volunteer";
  if (role === "Shelter") return "Shelter";
  return "Overview";
}

export function App() {
  const [session, setSessionState] = useState<UserSession | null>(() => getSession());
  const [snowPaused, setSnowPaused] = useState(false);
  const [nameInput, setNameInput] = useState("");
  const [roleInput, setRoleInput] = useState<Role>("Volunteer");
  const [activeTab, setActiveTab] = useState<ScreenTab>(() =>
    session ? defaultTabForRole(session.role) : "Overview",
  );

  function handleRoleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = nameInput.trim();
    if (!trimmed) return;
    const next = setSession({ role: roleInput, name: trimmed });
    setSessionState(next);
    setActiveTab(defaultTabForRole(next.role));
  }

  function handleSwitchUser() {
    clearSession();
    setSessionState(null);
    setNameInput("");
  }

  if (!session) {
    return (
      <main className="winter-landing">
        <div className="landing-frame">
          <header className="landing-brand">
            <span className="blanket-mark" aria-hidden="true" />
            <span>Blanket Run</span>
          </header>
          <div className="landing-grid">
            <section className="landing-copy">
              <h1>
                Keep winter donations <span>moving.</span>
              </h1>
              <p>
                Track blankets and jackets, coordinate pickups, and get supplies to shelters that
                need them.
              </p>
            </section>
            <WinterScene />
            <form className="panel picker-form landing-form" onSubmit={handleRoleSubmit}>
              <h2>Choose your role</h2>
              <label>
                Role
                <select value={roleInput} onChange={(e) => setRoleInput(e.target.value as Role)}>
                  {ROLES.map((role) => (
                    <option key={role} value={role}>
                      {role}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Name
                <input
                  type="text"
                  placeholder="e.g. Alex"
                  value={nameInput}
                  onChange={(e) => setNameInput(e.target.value)}
                  required
                />
              </label>
              <button type="submit" className="landing-continue">
                Continue
              </button>
            </form>
          </div>
        </div>
      </main>
    );
  }

  return (
    <div className="dispatch-app">
      <DispatchScenery paused={snowPaused} />
      <div className="container dispatch-shell">
        <header className="topbar winter-masthead">
          <div className="app-identity">
            <span className="blanket-mark" aria-hidden="true" />
            <div className="app-identity-text">
              <h1>Blanket Run</h1>
              <span className="badge">
                {session.name} · {session.role}
              </span>
            </div>
          </div>
          <div className="dispatch-header-actions">
            <button
              type="button"
              className="dispatch-snow-toggle"
              onClick={() => setSnowPaused(!snowPaused)}
            >
              {snowPaused ? "Play snow" : "Pause snow"}
            </button>
            <button type="button" className="secondary" onClick={handleSwitchUser}>
              Switch role
            </button>
          </div>
        </header>

        <nav className="tabs" aria-label="Primary">
          {TABS.map((tab) => (
            <button
              key={tab}
              type="button"
              className={activeTab === tab ? "tab active" : "tab"}
              aria-current={activeTab === tab ? "page" : undefined}
              onClick={() => setActiveTab(tab)}
            >
              {tab}
            </button>
          ))}
        </nav>

        <main className="panel">
          {activeTab === "Overview" && <Overview session={session} />}
          {activeTab === "Volunteer" && <Volunteer session={session} />}
          {activeTab === "Shelter" && <Shelter session={session} />}
          {activeTab === "Coordinator" && <Coordinator session={session} />}
          {activeTab === "Map" && <MapView session={session} />}
        </main>
      </div>
    </div>
  );
}

export default App;
