import { createHighlighterCore } from "shiki/core";
import { createJavaScriptRegexEngine } from "shiki/engine/javascript";
import bash from "shiki/dist/langs/bash.mjs";
import javascript from "shiki/dist/langs/javascript.mjs";
import json from "shiki/dist/langs/json.mjs";
import jsx from "shiki/dist/langs/jsx.mjs";
import markdown from "shiki/dist/langs/markdown.mjs";
import python from "shiki/dist/langs/python.mjs";
import shellscript from "shiki/dist/langs/shellscript.mjs";
import shellsession from "shiki/dist/langs/shellsession.mjs";
import sql from "shiki/dist/langs/sql.mjs";
import tsx from "shiki/dist/langs/tsx.mjs";
import typescript from "shiki/dist/langs/typescript.mjs";
import yaml from "shiki/dist/langs/yaml.mjs";
import githubDark from "shiki/dist/themes/github-dark.mjs";
import githubLight from "shiki/dist/themes/github-light.mjs";

type ThemeName = "github-light" | "github-dark";

interface HighlightToken {
  bgColor?: string;
  color?: string;
  content: string;
  htmlAttrs?: Record<string, string>;
  htmlStyle?: Record<string, string>;
  offset?: number;
}

interface HighlightResult {
  bg?: string;
  fg?: string;
  rootStyle?: string | false;
  tokens: HighlightToken[][];
}

interface HighlightOptions {
  code: string;
  language: string;
  themes: [ThemeName, ThemeName];
}

interface CodeHighlighterPlugin {
  getSupportedLanguages: () => string[];
  getThemes: () => [ThemeName, ThemeName];
  highlight: (
    options: HighlightOptions,
    callback?: (result: HighlightResult) => void,
  ) => HighlightResult | null;
  name: "shiki";
  supportsLanguage: (language: string) => boolean;
  type: "code-highlighter";
}

const THEMES: [ThemeName, ThemeName] = ["github-light", "github-dark"];

// Keep the chat path boring and predictable: only ship the languages we actually
// want to highlight, and render everything else as plain text.
const LANGUAGE_LOADERS = {
  bash,
  javascript,
  json,
  jsx,
  markdown,
  python,
  shellscript,
  shellsession,
  sql,
  tsx,
  typescript,
  yaml,
} as const;

const LANGUAGE_ALIASES: Record<string, keyof typeof LANGUAGE_LOADERS> = {
  bash: "bash",
  javascript: "javascript",
  js: "javascript",
  json: "json",
  jsx: "jsx",
  markdown: "markdown",
  md: "markdown",
  py: "python",
  python: "python",
  sh: "shellscript",
  shell: "shellscript",
  shellscript: "shellscript",
  shellsession: "shellsession",
  sql: "sql",
  ts: "typescript",
  tsx: "tsx",
  typescript: "typescript",
  yaml: "yaml",
  yml: "yaml",
  zsh: "bash",
};

let highlighterPromise: Promise<Awaited<ReturnType<typeof createHighlighterCore>>> | null = null;
let highlighter: Awaited<ReturnType<typeof createHighlighterCore>> | null = null;

const MAX_RESULT_CACHE_ENTRIES = 100;
const resultCache = new Map<string, HighlightResult>();
const pendingCallbacks = new Map<string, Set<(result: HighlightResult) => void>>();

function normalizeLanguage(language: string): keyof typeof LANGUAGE_LOADERS | null {
  return LANGUAGE_ALIASES[language.trim().toLowerCase()] ?? null;
}

function normalizeCode(code: string): string {
  return code.replace(/\n+$/g, "");
}

function createPlainTextResult(code: string): HighlightResult {
  const lines = normalizeCode(code).split("\n");
  const normalizedLines = lines.length > 0 ? lines : [""];

  return {
    bg: "transparent",
    fg: "inherit",
    tokens: normalizedLines.map((line) => [
      {
        bgColor: "transparent",
        color: "inherit",
        content: line,
        htmlStyle: {},
        offset: 0,
      },
    ]),
  };
}

function getCacheKey({ code, themes }: HighlightOptions, resolvedLanguage: string): string {
  return `${resolvedLanguage}:${themes[0]}:${themes[1]}:${normalizeCode(code)}`;
}

async function getHighlighter() {
  if (highlighter) {
    return highlighter;
  }

  if (!highlighterPromise) {
    highlighterPromise = createHighlighterCore({
      themes: [githubLight, githubDark],
      langs: Object.values(LANGUAGE_LOADERS),
      engine: createJavaScriptRegexEngine({ forgiving: true }),
    }).then((instance) => {
      highlighter = instance;
      return instance;
    });
  }

  return highlighterPromise;
}

function runHighlight(options: HighlightOptions, resolvedLanguage: keyof typeof LANGUAGE_LOADERS): HighlightResult {
  const normalizedCode = normalizeCode(options.code);
  const tokensResult = highlighter!.codeToTokens(normalizedCode, {
    lang: resolvedLanguage,
    themes: {
      light: options.themes[0],
      dark: options.themes[1],
    },
  });

  return {
    bg: tokensResult.bg,
    fg: tokensResult.fg,
    rootStyle: tokensResult.rootStyle,
    tokens: tokensResult.tokens.map((line) =>
      line.map((token) => ({
        bgColor: token.bgColor,
        color: token.color,
        content: token.content,
        htmlStyle: token.htmlStyle,
        offset: token.offset,
      })),
    ),
  };
}

function flushPending(cacheKey: string, result: HighlightResult) {
  const callbacks = pendingCallbacks.get(cacheKey);
  if (!callbacks) {
    return;
  }

  for (const callback of callbacks) {
    callback(result);
  }

  pendingCallbacks.delete(cacheKey);
}

function rememberResult(cacheKey: string, result: HighlightResult) {
  if (!resultCache.has(cacheKey) && resultCache.size >= MAX_RESULT_CACHE_ENTRIES) {
    const oldestKey = resultCache.keys().next().value;
    if (typeof oldestKey === "string") {
      resultCache.delete(oldestKey);
    }
  }
  resultCache.set(cacheKey, result);
}

export const __codeHighlighterTestUtils = {
  reset() {
    resultCache.clear();
    pendingCallbacks.clear();
    highlighter = null;
    highlighterPromise = null;
  },
  cacheSize() {
    return resultCache.size;
  },
  has(cacheKey: string) {
    return resultCache.has(cacheKey);
  },
  remember(cacheKey: string, result: HighlightResult) {
    rememberResult(cacheKey, result);
  },
  maxCacheEntries: MAX_RESULT_CACHE_ENTRIES,
};

export function createCodeHighlighterPlugin(): CodeHighlighterPlugin {
  return {
    name: "shiki",
    type: "code-highlighter",
    getSupportedLanguages() {
      return Object.keys(LANGUAGE_ALIASES);
    },
    getThemes() {
      return THEMES;
    },
    supportsLanguage(language) {
      return normalizeLanguage(language) !== null;
    },
    highlight(options, callback) {
      const resolvedLanguage = normalizeLanguage(options.language);
      if (!resolvedLanguage) {
        return createPlainTextResult(options.code);
      }

      const cacheKey = getCacheKey(options, resolvedLanguage);
      const cached = resultCache.get(cacheKey);
      if (cached) {
        return cached;
      }

      if (highlighter) {
        const result = runHighlight(options, resolvedLanguage);
        rememberResult(cacheKey, result);
        return result;
      }

      if (callback) {
        const callbacks = pendingCallbacks.get(cacheKey) ?? new Set();
        callbacks.add(callback);
        pendingCallbacks.set(cacheKey, callbacks);
      }

      void getHighlighter()
        .then(() => {
          const result = resultCache.get(cacheKey) ?? runHighlight(options, resolvedLanguage);
          rememberResult(cacheKey, result);
          flushPending(cacheKey, result);
        })
        .catch(() => {
          const result = createPlainTextResult(options.code);
          rememberResult(cacheKey, result);
          flushPending(cacheKey, result);
        });

      return null;
    },
  };
}
