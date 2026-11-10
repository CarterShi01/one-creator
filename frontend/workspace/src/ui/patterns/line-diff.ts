/** A small line diff for history views: LCS on the changed middle, bounded. */
export interface DiffLine {
  readonly kind: "same" | "add" | "remove";
  readonly text: string;
  /** 1-based line numbers in the old / new text. */
  readonly before?: number;
  readonly after?: number;
}

/** Above this many cells the LCS table is skipped and the middle is shown as remove + add. */
export const LINE_DIFF_CELL_LIMIT = 2_000_000;

function lines(value: string): string[] {
  if (!value) return [];
  const parts = value.replace(/\r\n/g, "\n").split("\n");
  if (parts.at(-1) === "") parts.pop();
  return parts;
}

export function lineDiff(before: string, after: string, cellLimit = LINE_DIFF_CELL_LIMIT): DiffLine[] {
  const left = lines(before);
  const right = lines(after);
  let start = 0;
  while (start < left.length && start < right.length && left[start] === right[start]) start += 1;
  let endLeft = left.length;
  let endRight = right.length;
  while (endLeft > start && endRight > start && left[endLeft - 1] === right[endRight - 1]) { endLeft -= 1; endRight -= 1; }
  const out: DiffLine[] = [];
  for (let index = 0; index < start; index += 1) out.push({ kind: "same", text: left[index]!, before: index + 1, after: index + 1 });
  const a = left.slice(start, endLeft);
  const b = right.slice(start, endRight);
  if (a.length * b.length > cellLimit) {
    a.forEach((text, index) => out.push({ kind: "remove", text, before: start + index + 1 }));
    b.forEach((text, index) => out.push({ kind: "add", text, after: start + index + 1 }));
  } else {
    // table[i][j] = LCS length of a[i..] and b[j..]
    const width = b.length + 1;
    const table = new Uint32Array((a.length + 1) * width);
    for (let i = a.length - 1; i >= 0; i -= 1) {
      for (let j = b.length - 1; j >= 0; j -= 1) {
        table[i * width + j] = a[i] === b[j] ? table[(i + 1) * width + j + 1]! + 1
          : Math.max(table[(i + 1) * width + j]!, table[i * width + j + 1]!);
      }
    }
    let i = 0;
    let j = 0;
    while (i < a.length || j < b.length) {
      if (i < a.length && j < b.length && a[i] === b[j]) {
        out.push({ kind: "same", text: a[i]!, before: start + i + 1, after: start + j + 1 }); i += 1; j += 1;
      } else if (j < b.length && (i >= a.length || table[i * width + j + 1]! >= table[(i + 1) * width + j]!)) {
        out.push({ kind: "add", text: b[j]!, after: start + j + 1 }); j += 1;
      } else {
        out.push({ kind: "remove", text: a[i]!, before: start + i + 1 }); i += 1;
      }
    }
  }
  for (let index = 0; index < left.length - endLeft; index += 1) {
    out.push({ kind: "same", text: left[endLeft + index]!, before: endLeft + index + 1, after: endRight + index + 1 });
  }
  return out;
}

export function diffStats(diff: readonly DiffLine[]): { readonly added: number; readonly removed: number } {
  return { added: diff.filter((line) => line.kind === "add").length, removed: diff.filter((line) => line.kind === "remove").length };
}
