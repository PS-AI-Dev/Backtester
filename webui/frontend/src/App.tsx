import { createContext, useContext, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";

import DataPage from "./pages/DataPage";
import ResultsPage from "./pages/ResultsPage";
import RunsPage from "./pages/RunsPage";
import StrategiesPage from "./pages/StrategiesPage";

const ThemeContext = createContext<"light" | "dark">("light");
export const useTheme = () => useContext(ThemeContext);

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() =>
    window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light",
  );
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  return (
    <ThemeContext.Provider value={theme}>
      <div className="shell">
        <header className="topbar">
          <span className="brand">Backtester</span>
          <nav>
            <NavLink to="/data">Data</NavLink>
            <NavLink to="/strategies">Strategies</NavLink>
            <NavLink to="/runs">Runs</NavLink>
          </nav>
          <span className="spacer" />
          <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
            {theme === "dark" ? "Light" : "Dark"} mode
          </button>
        </header>
        <main className="page">
          <div className="page-inner">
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
