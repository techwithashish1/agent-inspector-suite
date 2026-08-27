import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { loadRuntimeConfig } from "./api/config";
import TracesPage from "./pages/TracesPage";
import TraceFlowPage from "./pages/TraceFlowPage";
import ViolationsPage from "./pages/ViolationsPage";
import { MoonIcon, SunIcon, TracesIcon, ViolationsIcon } from "./components/icons";

type ThemeName = "light" | "dark";

function getStoredTheme(): ThemeName | null {
  const v = localStorage.getItem("theme");
  return v === "light" || v === "dark" ? v : null;
}

function getSystemPrefersDark(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-color-scheme: dark)").matches;
}

/** Explicit choice (persisted) wins and is stamped as data-theme on <html>;
 * with no stored choice, "system" tracks the OS setting live via a
 * matchMedia listener and leaves the attribute unset (theme.css's
 * prefers-color-scheme block takes over). */
function useTheme() {
  const [stored, setStored] = useState<ThemeName | null>(() => getStoredTheme());
  const [systemDark, setSystemDark] = useState(getSystemPrefersDark);

  useEffect(() => {
    const mql = window.matchMedia("(prefers-color-scheme: dark)");
    const handler = (e: MediaQueryListEvent) => setSystemDark(e.matches);
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, []);

  useEffect(() => {
    if (stored) {
      document.documentElement.setAttribute("data-theme", stored);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  }, [stored]);

  const theme: ThemeName = stored ?? (systemDark ? "dark" : "light");
  const toggle = () => setStored(theme === "dark" ? "light" : "dark");
  return { theme, toggle };
}

export default function App() {
  const [envLabel, setEnvLabel] = useState<string | null>(null);
  const { theme, toggle } = useTheme();

  useEffect(() => {
    loadRuntimeConfig()
      .then((cfg) => setEnvLabel(cfg.environmentLabel ?? null))
      .catch(() => setEnvLabel("config error"));
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <span className="brand-mark">AI</span>
          <span className="brand-name">Agent Inspector</span>
        </div>

        <nav className="sidebar-nav">
          <NavLink to="/" end className={({ isActive }) => (isActive ? "active" : "")}>
            <TracesIcon />
            Traces
          </NavLink>
          <NavLink to="/violations" className={({ isActive }) => (isActive ? "active" : "")}>
            <ViolationsIcon />
            Violations
          </NavLink>
        </nav>

        <div className="sidebar-footer">
          {envLabel && <span className="env-badge">{envLabel}</span>}
          <button className="theme-toggle" onClick={toggle} title="Toggle color theme">
            {theme === "dark" ? <SunIcon /> : <MoonIcon />}
            {theme === "dark" ? "Light mode" : "Dark mode"}
          </button>
        </div>
      </aside>

      <main className="app-main">
        <Routes>
          <Route path="/" element={<TracesPage />} />
          <Route path="/traces/:orgId/:traceId" element={<TraceFlowPage />} />
          <Route path="/violations" element={<ViolationsPage />} />
        </Routes>
      </main>
    </div>
  );
}
