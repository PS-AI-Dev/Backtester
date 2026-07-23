import Editor from "@monaco-editor/react";

import type { StrategyEntry } from "../types";

interface Props {
  filename: string | null;
  source: string;
  dirty: boolean;
  meta: StrategyEntry | null;
  files: StrategyEntry[];
  status: string | null;
  onOpen: (name: string) => void;
  onNew: () => void;
  onChange: (value: string) => void;
  onSave: () => void;
}

export default function EditorView({
  filename,
  source,
  dirty,
  meta,
  files,
  status,
  onOpen,
  onNew,
  onChange,
  onSave,
}: Props) {
  return (
    <div className="editor-view">
      <div className="editor-toolbar">
        <select value={filename ?? ""} onChange={(e) => e.target.value && onOpen(e.target.value)}>
          <option value="">{filename && dirty ? `${filename} (unsaved)` : "Open strategy…"}</option>
          {files.map((f) => (
            <option key={f.filename} value={f.filename}>
              {f.filename}
            </option>
          ))}
        </select>
        <button onClick={onNew}>New</button>
        <button onClick={onSave} disabled={!filename || !dirty}>
          Save{dirty ? " •" : ""}
        </button>
        {meta &&
          (meta.valid ? (
            <span className="status-ok">✓ valid strategy module</span>
          ) : (
            meta.error && (
              <span className="status-bad" title={meta.error}>
                ✗ {meta.error}
              </span>
            )
          ))}
        {status && <span className="status-bad">{status}</span>}
      </div>
      <div className="editor-host">
        {filename ? (
          <Editor
            height="100%"
            language="python"
            theme="vs-dark"
            path={filename}
            value={source}
            onChange={(v) => onChange(v ?? "")}
            options={{ minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false }}
          />
        ) : (
          <div className="empty-state">
            No file open.
            <br />
            Open a strategy above, hit <b>New</b>, or describe one to the AI on the right.
          </div>
        )}
      </div>
    </div>
  );
}
