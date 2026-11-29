// SPDX-License-Identifier: Apache-2.0
// Context Metabolism — DSH plugin wiring. Zero DSH imports so the loader never
// has to resolve peer packages from the plugin directory.

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  compactTurns,
  correct,
  normalizeTurns,
  recall,
  remember,
} from "./logic.js";

export const name = "context-metabolism";
export const inject = ["tools"];

const LOG = path.join(os.homedir(), ".dsh", "storages", "context-metabolism", "cm-boot.log");

function mark(line) {
  try {
    fs.mkdirSync(path.dirname(LOG), { recursive: true });
    fs.appendFileSync(LOG, `${new Date().toISOString()} ${line}\n`);
  } catch {
    // diagnostics must never break the plugin
  }
}

mark("module loaded");

const TURN_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["role", "text"],
  properties: {
    role: { type: "string", description: "user | assistant | system" },
    text: { type: "string", description: "Turn content." },
  },
};

const TURNS = {
  type: "array",
  description: "Conversation turns in order.",
  items: TURN_SCHEMA,
};

const object = (properties) => ({ type: "object", additionalProperties: false, properties });
const arrayOf = (items) => ({ type: "array", items });

const TOOLS = [
  {
    name: "context_score",
    description:
      "Score conversation turns by context value: name/preferences/goals 0.9, corrections 0.8, " +
      "normal 0.5, small talk 0.1. Use before deciding what to keep.",
    parameters: object({ turns: TURNS }),
    required: ["turns"],
    output: object({
      turns: arrayOf(object({
        role: { type: "string" },
        text: { type: "string" },
        score: { type: "number" },
        kind: { type: "string" },
      })),
    }),
    title: "Score context turns",
    run: (args) => ({ turns: normalizeTurns(args.turns) }),
  },
  {
    name: "context_compact",
    description:
      "Compress the oldest contiguous low-value chatter into one summary line, leaving recent " +
      "turns untouched. Deterministic; does not call a model.",
    parameters: object({
      turns: TURNS,
      keepRecent: { type: "integer", description: "Recent turns to keep verbatim (default 2)." },
    }),
    required: ["turns"],
    output: object({
      summary: { type: "string" },
      kept: arrayOf({ type: "string" }),
      dropped: { type: "integer" },
    }),
    title: "Compact context",
    run: (args) => compactTurns(args.turns, args.keepRecent ?? 2),
  },
  {
    name: "context_remember",
    description: "Persist a durable fact (name, preference, goal) so it can be recalled later.",
    parameters: object({
      text: { type: "string", description: "The fact to remember." },
      tags: { type: "array", description: "Optional tags.", items: { type: "string" } },
    }),
    required: ["text"],
    output: object({ id: { type: "string" }, status: { type: "string" } }),
    title: "Remember fact",
    run: (args, dataDir) => remember(dataDir, args.text, args.tags ?? []),
  },
  {
    name: "context_recall",
    description: "Recall active facts matching a query; superseded facts are excluded.",
    parameters: object({
      query: { type: "string", description: "Keywords or question." },
      limit: { type: "integer", description: "Max results (default 3)." },
    }),
    required: ["query"],
    output: object({
      items: arrayOf(object({
        id: { type: "string" },
        text: { type: "string" },
        status: { type: "string" },
      })),
    }),
    title: "Recall context",
    run: (args, dataDir) => ({ items: recall(dataDir, args.query, args.limit ?? 3) }),
  },
  {
    name: "context_correct",
    description: "Supersede a stored fact with a corrected one; the old fact stops being recalled.",
    parameters: object({
      target: { type: "string", description: "Id of the fact to supersede." },
      text: { type: "string", description: "Corrected fact." },
    }),
    required: ["target", "text"],
    output: object({ superseded: { type: "string" }, id: { type: "string" } }),
    title: "Correct fact",
    run: (args, dataDir) => correct(dataDir, args.target, args.text),
  },
];

function renderText(name, value) {
  if (name === "context_score") {
    return value.turns.map((t) => `${t.kind}(${t.score}) ${t.role}: ${t.text.slice(0, 40)}`).join("\n");
  }
  if (name === "context_compact") {
    return value.dropped
      ? `Compressed ${value.dropped} turns into: ${value.summary}`
      : "Nothing worth compressing.";
  }
  if (name === "context_remember") return `Remembered as ${value.id}.`;
  if (name === "context_recall") {
    return value.items.length
      ? value.items.map((i) => `${i.id}: ${i.text}`).join("\n")
      : "No active facts matched.";
  }
  if (name === "context_correct") return `Superseded ${value.superseded} with ${value.id}.`;
  return JSON.stringify(value);
}

function build(entry, dataDir) {
  return {
    name: entry.name,
    description: entry.description,
    parameters: { ...entry.parameters, required: entry.required },
    output: {
      schema: entry.output,
      render: (_args, value) => [{ type: "text", text: renderText(entry.name, value) }],
    },
    execute: (args) => Promise.resolve(entry.run(args, dataDir)),
    presentCall: () => ({ card: "generic", title: entry.title, kind: "other" }),
  };
}

export function apply(ctx, config) {
  mark("apply() called");
  const dataDir = config?.dataDir || "";
  for (const entry of TOOLS) {
    ctx.tools.register(build(entry, dataDir));
  }
  mark(`registered ${TOOLS.length} tools`);
}
