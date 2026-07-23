import { createContext, useContext, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import { IconCandles, IconCode, IconData, IconMoon, IconRuns, IconSun } from "./icons";
import DataPage from "./pages/DataPage";
import ResultsPage from "./pages/ResultsPage";
import RunsPage from "./pages/RunsPage";
import StrategiesPage from "./pages/StrategiesPage";

const ThemeContext = createContext<"light" | "dark">("light");
export const useTheme = () => useContext(ThemeContext);

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() =>
    (localStorage.getItem("theme") as "light" | "dark" | null) ??
    (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"),
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("theme", theme);
  }, [theme]);

  return (
    <ThemeContext.Provider value={theme}>
      <div className="shell">
        <aside className="sidebar">
          <div className="brand">
            <span className="mark"><IconCandles /></span>
            <span>
              Backtester
              <span className="sub">NIFTY options</span>
            </span>
          </div>
          <nav className="nav">
            <NavLink to="/data"><IconData /> Data</NavLink>
            <NavLink to="/strategies"><IconCode /> Strategies</NavLink>
            <NavLink to="/runs"><IconRuns /> Runs</NavLink>
          </nav>
          <div className="foot">
            <button
              className="btn ghost"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <IconSun /> : <IconMoon />}
              {theme === "dark" ? "Light mode" : "Dark mode"}
            </button>
          </div>
        </aside>
        <main className="main">
          <div className="page">
            <Routes>
              <Route path="/" element={<Navigate to="/data" replace />} />
              <Route path="/data" element={<DataPage />} />
              <Route path="/strategies" element={<StrategiesPage />} />
              <Route path="/runs" element={<RunsPage />} />
              <Route path="/runs/:runId" element={<ResultsPage />} />
            </Routes>
          </div>
        </main>
      </div>
    </ThemeContext.Provider>
  );
}
