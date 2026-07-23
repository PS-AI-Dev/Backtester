import { createContext, useContext, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { IconChart, IconCode, IconData, IconGear, IconLogo, IconMoon, IconRuns, IconSun } from "./icons";
import { loadSettings } from "./settings";
import AdminDataPage from "./pages/AdminDataPage";
import AdminSettingsPage from "./pages/AdminSettingsPage";
import ChartWorkspace from "./pages/ChartWorkspace";
import ResultsPage from "./pages/ResultsPage";
import RunsPage from "./pages/RunsPage";
import StrategiesPage from "./pages/StrategiesPage";

const ThemeContext = createContext<"light" | "dark">("dark");
export const useTheme = () => useContext(ThemeContext);

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() =>
    (localStorage.getItem("tv-theme") as "light" | "dark" | null) ?? loadSettings().theme,
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("tv-theme", theme);
  }, [theme]);

  return (
    <ThemeContext.Provider value={theme}>
      <div className="shell">
        <aside className="rail">
          <span className="logo" title="Backtester Terminal"><IconLogo /></span>
          <NavLink to="/chart" title="Chart"><IconChart /></NavLink>
          <NavLink to="/strategies" title="Strategies"><IconCode /></NavLink>
          <NavLink to="/runs" title="Runs"><IconRuns /></NavLink>
          <div className="sep" />
          <span className="grouplbl">ADMIN</span>
          <NavLink to="/admin/data" title="Data (admin)"><IconData /></NavLink>
          <NavLink to="/admin/settings" title="Settings (admin)"><IconGear /></NavLink>
          <div className="spacer" />
          <button
            className="railbtn"
            title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <IconSun /> : <IconMoon />}
          </button>
        </aside>
        <main className="main">
          <Routes>
            <Route path="/" element={<Navigate to="/chart" replace />} />
            <Route path="/chart" element={<ChartWorkspace />} />
            <Route path="/strategies" element={<Scroll><StrategiesPage /></Scroll>} />
            <Route path="/runs" element={<Scroll><RunsPage /></Scroll>} />
            <Route path="/runs/:runId" element={<Scroll><ResultsPage /></Scroll>} />
            <Route path="/admin/data" element={<Scroll><AdminDataPage /></Scroll>} />
            <Route path="/admin/settings" element={<Scroll><AdminSettingsPage /></Scroll>} />
          </Routes>
        </main>
      </div>
    </ThemeContext.Provider>
  );
}

function Scroll({ children }: { children: React.ReactNode }) {
  return <div className="scrollpage"><div className="page">{children}</div></div>;
}
