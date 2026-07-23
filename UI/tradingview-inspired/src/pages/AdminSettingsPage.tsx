import { useState } from "react";

import { AppSettings, DEFAULT_SETTINGS, loadSettings, saveSettings } from "../settings";

export default function AdminSettingsPage() {
  const [s, setS] = useState<AppSettings>(loadSettings);
  const [note, setNote] = useState("");

  const set = (patch: Partial<AppSettings>) => { setS({ ...s, ...patch }); setNote(""); };

  const save = () => {
    saveSettings(s);
    setNote("Saved. New defaults apply to new sessions and fresh forms.");
  };

  const reset = () => {
    setS({ ...DEFAULT_SETTINGS });
    setNote("");
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Settings <span className="muted">admin</span></h1>
          <p className="sub">
            User-facing defaults. Stored in this browser for now — moves to the backend when
            real user accounts exist.
          </p>
        </div>
      </div>

      <div className="card" style={{ maxWidth: 560 }}>
        <div className="card-head"><h2>Defaults</h2></div>
        <div className="row">
          <div className="field">
            <label>Default theme</label>
            <select value={s.theme} onChange={(e) => set({ theme: e.target.value as AppSettings["theme"] })}>
              <option value="dark">Dark</option>
              <option value="light">Light</option>
            </select>
          </div>
          <div className="field">
            <label>Default symbol</label>
            <select value={s.defaultSymbol} onChange={(e) => set({ defaultSymbol: e.target.value })}>
              <option>NIFTY</option>
              <option>BANKNIFTY</option>
            </select>
          </div>
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <div className="field">
            <label>Initial cash</label>
            <input className="num" size={10} value={s.initialCash} onChange={(e) => set({ initialCash: e.target.value })} />
          </div>
          <div className="field">
            <label>Cost rate</label>
            <input className="num" size={7} value={s.costRate} onChange={(e) => set({ costRate: e.target.value })} />
          </div>
          <div className="field">
            <label>Naked margin rate</label>
            <input className="num" size={7} value={s.marginRate} onChange={(e) => set({ marginRate: e.target.value })} />
          </div>
        </div>
        <div className="row" style={{ marginTop: 16 }}>
          <button className="btn primary" onClick={save}>Save settings</button>
          <button className="btn" onClick={reset}>Reset to defaults</button>
        </div>
        {note && <p className="muted" style={{ marginBottom: 0 }}>{note}</p>}
      </div>
    </>
  );
}
