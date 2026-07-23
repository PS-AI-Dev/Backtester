import type { Tab } from "../types";

interface Props {
  tabs: Tab[];
  activeId: string;
  onSelect: (id: string) => void;
  onClose: (id: string) => void;
  onAdd: () => void;
}

export default function TabBar({ tabs, activeId, onSelect, onClose, onAdd }: Props) {
  return (
    <div className="window-tabs">
      {tabs.map((tab) => (
        <div
          key={tab.id}
          className={`window-tab ${tab.id === activeId ? "active" : ""}`}
          onClick={() => onSelect(tab.id)}
        >
          <span className="window-tab-label">
            {tab.symbol}
            {tab.dirty && <span className="window-tab-dirty" title="unsaved changes">•</span>}
          </span>
          {tabs.length > 1 && (
            <button
              className="window-tab-close"
              aria-label="Close window"
              onClick={(e) => {
                e.stopPropagation();
                onClose(tab.id);
              }}
            >
              ×
            </button>
          )}
        </div>
      ))}
      <button className="window-tab-add" title="New window" onClick={onAdd}>
        +
      </button>
    </div>
  );
}
