import { useEffect, useRef, useState } from "react";

import { api } from "../api";
import type { GenResult, RefineContext } from "../types";

interface Message {
  role: "user" | "ai" | "error";
  text?: string;
  gen?: GenResult;
}

interface Props {
  filename: string | null;
  source: string;
  logic: string[];
  refine: RefineContext | null;
  onLogic: (logic: string[]) => void;
  onOpenGenerated: (filename: string, code: string) => void;
  onSaved: () => void;
}

export default function ChatPanel({
  filename,
  source,
  logic,
  refine,
  onLogic,
  onOpenGenerated,
  onSaved,
}: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [attach, setAttach] = useState(true);
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (refine) setInput(refine.text);
  }, [refine]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [messages, busy]);

  const send = async () => {
    const text = input.trim();
    if (!text || busy) return;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setBusy(true);
    const description =
      attach && source.trim()
        ? `${text}\n\nRefine this existing strategy (${filename ?? "untitled"}):\n\`\`\`python\n${source}\n\`\`\``
        : text;
    try {
      const gen = await api.generate(description);
      setMessages((m) => [...m, { role: "ai", gen }]);
      onLogic(gen.logic); // Logic section reflects the newest proposal
    } catch (e: any) {
      setMessages((m) => [...m, { role: "error", text: `AI request failed: ${e.message ?? e}` }]);
    } finally {
      setBusy(false);
    }
  };

  const save = async (gen: GenResult) => {
    try {
      await api.saveStrategy(gen.filename, gen.code);
      setMessages((m) => [...m, { role: "ai", text: `Saved ${gen.filename}.` }]);
      onSaved();
    } catch (e: any) {
      setMessages((m) => [...m, { role: "error", text: `Save failed: ${e.message ?? e}` }]);
    }
  };

  return (
    <div className="chat">
      <div className="logic-section">
        <div className="logic-title">Logic {filename && <span className="logic-file">· {filename}</span>}</div>
        {logic.length ? (
          <ul className="logic-list">
            {logic.map((point, i) => (
              <li key={i}>{point}</li>
            ))}
          </ul>
        ) : (
          <div className="logic-empty">No strategy logic yet — describe one below.</div>
        )}
      </div>

      <div className="chat-head">AI Assistant</div>
      <div className="chat-scroll" ref={scrollRef}>
        {!messages.length && (
          <div className="hint">
            Describe the strategy you want in plain English — I'll write the formula file and show its
            logic as bullet points to approve.
          </div>
        )}
        {messages.map((msg, i) =>
          msg.gen ? (
            <div key={i} className="msg ai">
              <span className="gen-file">{msg.gen.filename}</span>{" "}
              {msg.gen.valid ? (
                <span className="valid">✓ validated</span>
              ) : (
                <span className="invalid">✗ {msg.gen.error ?? "failed validation"}</span>
              )}
              <ul>
                {msg.gen.logic.map((point, k) => (
                  <li key={k}>{point}</li>
                ))}
              </ul>
              <div className="gen-actions">
                <button onClick={() => onOpenGenerated(msg.gen!.filename, msg.gen!.code)}>Open in editor</button>
                <button className="primary" onClick={() => save(msg.gen!)}>
                  Save file
                </button>
              </div>
            </div>
          ) : (
            <div key={i} className={`msg ${msg.role}`}>
              {msg.text}
            </div>
          ),
        )}
        {busy && <div className="hint">Writing the strategy…</div>}
      </div>
      <div className="chat-input">
        <textarea
          placeholder="e.g. Sell a weekly ATM straddle every Monday 9:30, exit at 40% profit or expiry"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
        />
        <div className="row">
          <label className="attach">
            <input type="checkbox" checked={attach} onChange={(e) => setAttach(e.target.checked)} />
            attach open file as context
          </label>
          <button className="primary" onClick={() => void send()} disabled={busy || !input.trim()}>
            Send
          </button>
        </div>
      </div>
    </div>
  );
}
