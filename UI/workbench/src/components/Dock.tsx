import { useRef, type ReactNode } from "react";

import type { DockTab } from "../types";

interface Props {
  open: boolean;
  height: number;
  tab: DockTab;
  onToggle: () => void;
  onTab: (tab: DockTab) => void;
  onHeight: (height: number) => void;
  children: ReactNode;
}

export default function Dock({ open, height, tab, onToggle, onTab, onHeight, children }: Props) {
  const dragging = useRef(false);

  const startDrag = (e: React.MouseEvent) => {
    if (!open) return;
    dragging.current = true;
    const startY = e.clientY;
    const startHeight = height;
    const move = (ev: MouseEvent) => {
      if (!dragging.current) return;
      onHeight(Math.min(Math.max(startHeight + (startY - ev.clientY), 160), window.innerHeight - 180));
    };
    const up = () => {
      dragging.current = false;
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };

  const pickTab = (next: DockTab) => {
    onTab(next);
    if (!open) onToggle();
  };

  return (
    <div className="dock" style={{ height: open ? height : 30 }}>
      <div className="dock-resize" onMouseDown={startDrag} />
      <div className="dock-header">
        <button className={open && tab === "editor" ? "active" : ""} onClick={() => pickTab("editor")}>
          Formula Editor
        </button>
        <button className={open && tab === "results" ? "active" : ""} onClick={() => pickTab("results")}>
          Backtest Results
        </button>
        <span className="grow" />
        <button onClick={onToggle} title={open ? "Collapse" : "Expand"}>
          {open ? "▾" : "▴"}
        </button>
      </div>
      {open && <div className="dock-body">{children}</div>}
    </div>
  );
}
