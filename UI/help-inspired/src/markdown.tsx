import type { ReactElement } from "react";

const escapeHtml = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const inline = (s: string) =>
  escapeHtml(s)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");

/** Tiny renderer for the AI analysis markdown: headings, lists, paragraphs. */
export function Markdown({ text }: { text: string }): ReactElement {
  const blocks: ReactElement[] = [];
  let list: string[] = [];
  let key = 0;

  const flushList = () => {
    if (!list.length) return;
    blocks.push(
      <ul key={key++}>
        {list.map((item, i) => (
          <li key={i} dangerouslySetInnerHTML={{ __html: inline(item) }} />
        ))}
      </ul>,
    );
    list = [];
  };

  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    const item = /^[-*]\s+(.*)$/.exec(line) ?? /^\d+\.\s+(.*)$/.exec(line);
    if (item) {
      list.push(item[1]);
      continue;
    }
    flushList();
    if (!line) continue;
    if (heading) {
      blocks.push(<h4 key={key++} dangerouslySetInnerHTML={{ __html: inline(heading[2]) }} />);
    } else {
      blocks.push(<p key={key++} dangerouslySetInnerHTML={{ __html: inline(line) }} />);
    }
  }
  flushList();
  return <div className="analysis">{blocks}</div>;
}

/** Bullet lines under a "Next experiments" style heading — the actionable pointers. */
export function extractPointers(markdown: string): string[] {
  const lines = markdown.split(/\r?\n/);
  const start = lines.findIndex((l) => /^#{1,4}\s+.*next experiment/i.test(l.trim()));
  if (start < 0) return [];
  const pointers: string[] = [];
  for (const raw of lines.slice(start + 1)) {
    const line = raw.trim();
    if (/^#{1,4}\s/.test(line)) break;
    const item = /^[-*]\s+(.*)$/.exec(line) ?? /^\d+\.\s+(.*)$/.exec(line);
    if (item) pointers.push(item[1].replace(/\*\*/g, ""));
  }
  return pointers;
}
