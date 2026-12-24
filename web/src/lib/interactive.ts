export type Selection = Record<string, string | number | string[]>;
type Base = { label: string };
export type Block = Base & (
  | { type: "range"; key: string; min: number; max: number; value: number }
  | { type: "text"; key: string; initial: string }
  | { type: "multi" | "select" | "steps"; key: string; options: string[]; details?: string[] }
  | { type: "metric"; from: string; rate: number; base: number; unit: string }
  | { type: "chart"; style: "line" | "bar"; labels: string[]; values: number[]; from?: string; filter?: string }
  | { type: "diff"; before: string; after: string }
);

export interface UiCard {
  index: number;
  revision: string;
  card: { title: string; id: string; blocks: Block[]; action: string };
  submission?: { id: string; status: string; values: Selection } | null;
}

// Only the authenticated server response supplies controls. Never interpret model code.
export function splitReply(text: string) {
  const parts: { text?: string; index?: number; pending?: boolean }[] = [];
  const fence = /^```whitz-ui[ \t]*\r?\n[\s\S]*?(?:^```[ \t]*\r?$|(?![\s\S]))/gm;
  let start = 0, index = 0;
  for (const match of text.matchAll(fence)) {
    if (match.index! > start) parts.push({ text: text.slice(start, match.index) });
    if (/\n```[ \t]*\r?$/.test(match[0])) parts.push({ index: index++ });
    else parts.push({ pending: true });
    start = match.index! + match[0].length;
  }
  if (start < text.length) parts.push({ text: text.slice(start) });
  return parts;
}

export function keyFor(b: Block, i: number) {
  return "key" in b ? b.key : "#" + i;
}

export function defaults(blocks: Block[]): Selection {
  const values: Selection = Object.create(null);
  blocks.forEach((b, i) => {
    if (b.type === "metric") return;
    values[keyFor(b, i)] = b.type === "range" ? b.value : b.type === "text" ? b.initial
      : b.type === "multi" ? [] : b.type === "chart" ? 0 : b.type === "diff" ? "after" : b.options[0];
  });
  return values;
}

export function chartPoints(b: Extract<Block, {type:"chart"}>, values: Selection) {
  const picks = b.filter && values[b.filter];
  const indices = b.labels.map((_, i) => i).filter(i => !picks || !Array.isArray(picks) || !picks.length || picks.includes(b.labels[i]));
  const data = indices.map(i => b.values[i] * (b.from ? Number(values[b.from]) : 1));
  const lo = Math.min(0, ...data), hi = Math.max(0, ...data);
  const y = (v: number) => 108 - (v - lo) / (hi - lo || 1) * 100;
  return data.map((v, i) => ({ index: indices[i], x: (i + .5) * 360 / data.length, y: y(v), zero: y(0), v }));
}
