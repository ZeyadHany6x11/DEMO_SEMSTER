import { Fragment, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * Small dependency-free Markdown renderer for Study Agent answers.
 * Supports headings, paragraphs, lists, code fences, inline code, bold/italic,
 * blockquotes, tables, horizontal rules and safe http(s) links.
 */

const INLINE_PATTERN =
  /(\*\*[^*\n]+\*\*|\*[^*\n]+\*|`[^`\n]+`|\[[^\]\n]+\]\((https?:\/\/[^)\s]+)\))/g;

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  const pattern = new RegExp(INLINE_PATTERN.source, "g");
  let index = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(
        <Fragment key={`${keyPrefix}-t-${index++}`}>{text.slice(lastIndex, match.index)}</Fragment>,
      );
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(
        <strong key={`${keyPrefix}-b-${index++}`} className="font-semibold text-foreground">
          {renderInline(token.slice(2, -2), `${keyPrefix}-b-${index}`)}
        </strong>,
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code
          key={`${keyPrefix}-c-${index++}`}
          className="rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.86em] text-foreground"
        >
          {token.slice(1, -1)}
        </code>,
      );
    } else if (token.startsWith("[")) {
      const linkMatch = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(token);
      if (linkMatch) {
        const label = linkMatch[1] ?? token;
        const href = linkMatch[2] ?? "#";
        nodes.push(
          <a
            key={`${keyPrefix}-a-${index++}`}
            href={href}
            target="_blank"
            rel="noreferrer noopener"
            className="font-medium text-primary underline underline-offset-2 hover:text-primary/80"
          >
            {renderInline(label, `${keyPrefix}-a-${index}`)}
          </a>,
        );
      } else {
        nodes.push(<Fragment key={`${keyPrefix}-x-${index++}`}>{token}</Fragment>);
      }
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(
        <em key={`${keyPrefix}-i-${index++}`} className="italic">
          {renderInline(token.slice(1, -1), `${keyPrefix}-i-${index}`)}
        </em>,
      );
    } else {
      nodes.push(<Fragment key={`${keyPrefix}-r-${index++}`}>{token}</Fragment>);
    }
    lastIndex = match.index + token.length;
  }
  if (lastIndex < text.length) {
    nodes.push(<Fragment key={`${keyPrefix}-tail`}>{text.slice(lastIndex)}</Fragment>);
  }
  return nodes;
}

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "paragraph"; lines: string[] }
  | { kind: "code"; language: string; lines: string[] }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[] }
  | { kind: "quote"; lines: string[] }
  | { kind: "table"; header: string[]; rows: string[][] }
  | { kind: "hr" };

const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/;

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function parseBlocks(markdown: string): Block[] {
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index] ?? "";
    const trimmed = line.trim();

    if (!trimmed) {
      index += 1;
      continue;
    }

    if (trimmed.startsWith("```")) {
      const language = trimmed.slice(3).trim();
      const codeLines: string[] = [];
      index += 1;
      while (index < lines.length && !(lines[index] ?? "").trim().startsWith("```")) {
        codeLines.push(lines[index] ?? "");
        index += 1;
      }
      if (index < lines.length) index += 1;
      blocks.push({ kind: "code", language, lines: codeLines });
      continue;
    }

    const heading = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1]?.length ?? 2, text: heading[2] ?? "" });
      index += 1;
      continue;
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push({ kind: "hr" });
      index += 1;
      continue;
    }

    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (index < lines.length && (lines[index] ?? "").trim().startsWith(">")) {
        quoteLines.push((lines[index] ?? "").trim().replace(/^>\s?/, ""));
        index += 1;
      }
      blocks.push({ kind: "quote", lines: quoteLines });
      continue;
    }

    if (
      trimmed.includes("|") &&
      index + 1 < lines.length &&
      TABLE_SEPARATOR.test(lines[index + 1] ?? "")
    ) {
      const header = splitTableRow(trimmed);
      index += 2;
      const rows: string[][] = [];
      while (index < lines.length && (lines[index] ?? "").trim().includes("|")) {
        rows.push(splitTableRow(lines[index] ?? ""));
        index += 1;
      }
      blocks.push({ kind: "table", header, rows });
      continue;
    }

    if (/^[-*+]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (index < lines.length) {
        const current = (lines[index] ?? "").trim();
        if (/^[-*+]\s+/.test(current)) {
          items.push(current.replace(/^[-*+]\s+/, ""));
          index += 1;
        } else if (
          items.length > 0 &&
          /^\s{2,}\S/.test(lines[index] ?? "") &&
          !/^\s{2,}[-*+]\s+/.test(lines[index] ?? "")
        ) {
          const lastIndex = items.length - 1;
          items[lastIndex] = `${items[lastIndex] ?? ""} ${current}`;
          index += 1;
        } else {
          break;
        }
      }
      blocks.push({ kind: "ul", items });
      continue;
    }

    if (/^\d+[.)]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (index < lines.length) {
        const current = (lines[index] ?? "").trim();
        if (/^\d+[.)]\s+/.test(current)) {
          items.push(current.replace(/^\d+[.)]\s+/, ""));
          index += 1;
        } else if (
          items.length > 0 &&
          /^\s{2,}\S/.test(lines[index] ?? "") &&
          !/^\s{2,}[-*+]\s+/.test(lines[index] ?? "")
        ) {
          const lastIndex = items.length - 1;
          items[lastIndex] = `${items[lastIndex] ?? ""} ${current}`;
          index += 1;
        } else {
          break;
        }
      }
      blocks.push({ kind: "ol", items });
      continue;
    }

    const paragraphLines: string[] = [];
    while (index < lines.length) {
      const current = (lines[index] ?? "").trim();
      if (
        !current ||
        current.startsWith("```") ||
        /^#{1,4}\s+/.test(current) ||
        /^[-*+]\s+/.test(current) ||
        /^\d+[.)]\s+/.test(current) ||
        current.startsWith(">") ||
        (current.includes("|") && TABLE_SEPARATOR.test(lines[index + 1] ?? ""))
      ) {
        break;
      }
      paragraphLines.push(current);
      index += 1;
    }
    if (paragraphLines.length) {
      blocks.push({ kind: "paragraph", lines: paragraphLines });
    } else {
      // Unknown line: keep it visible instead of looping forever.
      blocks.push({ kind: "paragraph", lines: [trimmed] });
      index += 1;
    }
  }
  return blocks;
}

export function StudyMarkdown({ text, className }: { text: string; className?: string }) {
  const blocks = parseBlocks(text);
  return (
    <div className={cn("space-y-3 text-[15px] leading-relaxed text-foreground/90", className)}>
      {blocks.map((block, blockIndex) => {
        const key = `md-${blockIndex}`;
        switch (block.kind) {
          case "heading": {
            if (block.level <= 2) {
              return (
                <h3
                  key={key}
                  className="pt-1 font-display text-[17px] font-bold text-foreground first:pt-0"
                >
                  {renderInline(block.text, key)}
                </h3>
              );
            }
            return (
              <h4
                key={key}
                className="pt-1 font-display text-[15px] font-bold text-foreground first:pt-0"
              >
                {renderInline(block.text, key)}
              </h4>
            );
          }
          case "paragraph":
            return (
              <p key={key}>
                {block.lines.map((line, lineIndex) => (
                  <Fragment key={`${key}-l-${lineIndex}`}>
                    {lineIndex > 0 && <br />}
                    {renderInline(line, `${key}-l-${lineIndex}`)}
                  </Fragment>
                ))}
              </p>
            );
          case "code":
            return (
              <pre
                key={key}
                className="overflow-x-auto rounded-xl border bg-muted/50 p-3 font-mono text-[13px] leading-6 text-foreground"
              >
                <code>{block.lines.join("\n")}</code>
              </pre>
            );
          case "ul":
            return (
              <ul key={key} className="space-y-1.5 ps-5 list-disc marker:text-primary">
                {block.items.map((item, itemIndex) => (
                  <li key={`${key}-i-${itemIndex}`} className="ps-1">
                    {renderInline(item, `${key}-i-${itemIndex}`)}
                  </li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol
                key={key}
                className="space-y-1.5 ps-5 list-decimal marker:font-semibold marker:text-primary"
              >
                {block.items.map((item, itemIndex) => (
                  <li key={`${key}-i-${itemIndex}`} className="ps-1">
                    {renderInline(item, `${key}-i-${itemIndex}`)}
                  </li>
                ))}
              </ol>
            );
          case "quote":
            return (
              <blockquote
                key={key}
                className="rounded-xl border-s-4 border-primary/40 bg-muted/40 px-4 py-2.5 text-sm text-muted-foreground"
              >
                {block.lines.map((line, lineIndex) => (
                  <Fragment key={`${key}-l-${lineIndex}`}>
                    {lineIndex > 0 && <br />}
                    {renderInline(line, `${key}-l-${lineIndex}`)}
                  </Fragment>
                ))}
              </blockquote>
            );
          case "table":
            return (
              <div key={key} className="overflow-x-auto rounded-xl border">
                <table className="w-full border-collapse text-sm">
                  <thead className="bg-muted/60">
                    <tr>
                      {block.header.map((cell, cellIndex) => (
                        <th
                          key={`${key}-h-${cellIndex}`}
                          className="border-b px-3 py-2 text-start font-semibold"
                        >
                          {renderInline(cell, `${key}-h-${cellIndex}`)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {block.rows.map((row, rowIndex) => (
                      <tr key={`${key}-r-${rowIndex}`} className="border-b last:border-b-0">
                        {row.map((cell, cellIndex) => (
                          <td
                            key={`${key}-r-${rowIndex}-c-${cellIndex}`}
                            className="px-3 py-2 align-top"
                          >
                            {renderInline(cell, `${key}-r-${rowIndex}-c-${cellIndex}`)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case "hr":
            return <hr key={key} className="border-border" />;
          default:
            return null;
        }
      })}
    </div>
  );
}
