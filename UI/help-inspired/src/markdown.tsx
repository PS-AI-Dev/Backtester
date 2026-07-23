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

export interface Pointer {
  category: string;
  text: string;
}

const POINTER_CATEGORIES = ["stop-loss", "strategy logic", "timeframe", "positional"];

/** Bullet lines under the Recommendations subheadings (Stop-loss/target,
 * Strategy logic, Timeframe, Positional vs intraday) — the actionable
 * pointers, tagged with the subheading they came from. Falls back to a
 * legacy "Next experiments" heading for older reports. */
export function extractPointers(markdown: string): Pointer[] {
  const lines = markdown.split(/\r?\n/);
  const pointers: Pointer[] = [];
  let category: string | null = null;
  for (const raw of lines) {
    const line = raw.trim();
    const heading = /^#{1,4}\s+(.*)$/.exec(line);
    if (heading) {
      const title = heading[1].trim();
      const known = POINTER_CATEGORIES.find((c) => title.toLowerCase().includes(c));
      category = known ? title : /next experiment/i.test(title) ? title : null;
      continue;
    }
    if (!category) continue;
    const item = /^[-*]\s+(.*)$/.exec(line) ?? /^\d+\.\s+(.*)$/.exec(line);
    if (item) pointers.push({ category, text: item[1].replace(/\*\*/g, "") });
  }
  return pointers;
}
