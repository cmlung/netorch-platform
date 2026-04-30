import { unified } from "unified";
import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import type { Root } from "mdast";

const markdownProcessor = unified().use(remarkParse).use(remarkGfm);
// Must stay in sync with renderBlock() switch cases below
const BLOCK_NODE_TYPES = new Set([
  "paragraph",
  "heading",
  "code",
  "list",
  "blockquote",
  "table",
  "thematicBreak",
  "html",
  "definition",
  "footnoteDefinition",
]);

type PlainTextRenderableNode = {
  type: string;
  children?: PlainTextRenderableNode[];
  value?: string;
  url?: string;
  alt?: string;
  ordered?: boolean;
  start?: number | null;
};

function normalizeTextOutput(text: string): string {
  return text
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function indentBlock(text: string, prefix: string): string {
  return text
    .split("\n")
    .map((line) => (line ? `${prefix}${line}` : prefix.trimEnd()))
    .join("\n");
}

function renderInlineChildren(
  children: PlainTextRenderableNode[],
): string {
  return children.map((child) => renderInline(child)).join("");
}

function renderInlineFallback(node: PlainTextRenderableNode): string {
  if (node.children && node.children.length > 0) {
    return node.children.map((child) => renderInline(child)).join("");
  }

  return typeof node.value === "string" ? node.value : "";
}

function renderInline(
  node: PlainTextRenderableNode,
): string {
  switch (node.type) {
    case "text":
      return node.value ?? "";
    case "strong":
    case "emphasis":
    case "delete":
      return renderInlineChildren(node.children ?? []);
    case "inlineCode":
      return node.value ?? "";
    case "break":
      return "\n";
    case "link": {
      const label = renderInlineChildren(node.children ?? []).trim();
      if (!node.url) return label;
      if (!label || label === node.url) return node.url;
      return `${label}: ${node.url}`;
    }
    case "image":
      return node.alt?.trim() ? `${node.alt}: ${node.url}` : (node.url ?? "");
    case "html":
      return "";
    default:
      return renderInlineFallback(node);
  }
}

function renderParagraph(node: PlainTextRenderableNode): string {
  return renderInlineChildren(node.children ?? []).trim();
}

function renderCodeBlock(node: PlainTextRenderableNode): string {
  return (node.value ?? "").trimEnd();
}

function renderListItem(node: PlainTextRenderableNode, marker: string): string {
  const renderedChildren = (node.children ?? [])
    .map((child) => renderBlock(child))
    .filter(Boolean);

  if (renderedChildren.length === 0) return marker;

  const [first, ...rest] = renderedChildren;
  const lines = [`${marker} ${first}`];
  for (const block of rest) {
    lines.push(indentBlock(block, "  "));
  }
  return lines.join("\n");
}

function renderList(node: PlainTextRenderableNode): string {
  const start = node.start ?? 1;
  return (node.children ?? [])
    .map((item, index) => {
      const marker = node.ordered ? `${start + index}.` : "-";
      return renderListItem(item, marker);
    })
    .join("\n");
}

function renderTableCell(node: PlainTextRenderableNode): string {
  return renderInlineChildren(node.children ?? []).trim();
}

function renderTableRow(node: PlainTextRenderableNode): string {
  return (node.children ?? []).map(renderTableCell).join(" | ");
}

function renderTable(node: PlainTextRenderableNode): string {
  return (node.children ?? []).map(renderTableRow).join("\n");
}

function renderBlockquote(node: PlainTextRenderableNode): string {
  const body = (node.children ?? [])
    .map((child) => renderBlock(child))
    .filter(Boolean)
    .join("\n\n");
  return indentBlock(body, "> ");
}

function renderBlockFallback(node: PlainTextRenderableNode): string {
  if (node.children && node.children.length > 0) {
    const parts: string[] = [];
    let inlineBuf = "";
    for (const child of node.children) {
      if (BLOCK_NODE_TYPES.has(child.type)) {
        if (inlineBuf) {
          parts.push(inlineBuf);
          inlineBuf = "";
        }
        const rendered = renderBlock(child);
        if (rendered) parts.push(rendered);
      } else {
        inlineBuf += renderInline(child);
      }
    }
    if (inlineBuf) parts.push(inlineBuf);
    return parts.join("\n\n");
  }

  return typeof node.value === "string" ? node.value : "";
}

// Known block types — keep in sync with BLOCK_NODE_TYPES set above
function renderBlock(node: PlainTextRenderableNode): string {
  switch (node.type) {
    case "paragraph":
      return renderParagraph(node);
    case "heading":
      return renderParagraph(node);
    case "code":
      return renderCodeBlock(node);
    case "list":
      return renderList(node);
    case "blockquote":
      return renderBlockquote(node);
    case "table":
      return renderTable(node);
    case "thematicBreak":
      return "---";
    case "html":
      return "";
    case "definition":
      return "";
    case "footnoteDefinition":
      return "";
    default:
      return renderBlockFallback(node);
  }
}

export function markdownToPlainText(markdown: string): string {
  if (!markdown.trim()) return "";

  const tree = markdownProcessor.parse(markdown) as Root;
  const blocks = (tree.children as PlainTextRenderableNode[]).map(renderBlock).filter(Boolean);
  return normalizeTextOutput(blocks.join("\n\n"));
}
