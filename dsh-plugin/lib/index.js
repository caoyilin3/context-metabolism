// SPDX-License-Identifier: Apache-2.0
// v0.2.2 — semantic recall + null-safe expire_at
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
  stats,
  sweep,
  DEFAULT_L2_DAYS,
  DEFAULT_L3_DAYS,
  TIERS,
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
      "Score conversation turns by context value and suggest a cache tier: L1 permanent " +
      "(identity/goals), L2 working (project state, sliding TTL), L3 transient (chatter).",
    parameters: object({ turns: TURNS }),
    required: ["turns"],
    output: object({
      turns: arrayOf(object({
        role: { type: "string" },
        text: { type: "string" },
        score: { type: "number" },
        kind: { type: "string" },
        tier: { type: "string" },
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
    description:
      "Persist a durable fact. Tier is auto-suggested (name/goal → L1, project state → L2, " +
      `chatter → L3) and can be forced. L1 never expires; L2 slides on recall (~${DEFAULT_L2_DAYS} days); L3 expires in ${DEFAULT_L3_DAYS} days.`,
    parameters: object({
      text: { type: "string", description: "The fact to remember." },
      tags: { type: "array", description: "Optional tags.", items: { type: "string" } },
      tier: {
        type: "string",
        enum: TIERS,
        description: "Force a cache tier: L1 permanent / L2 working / L3 transient.",
      },
    }),
    required: ["text"],
    output: object({
      id: { type: "string" },
      status: { type: "string" },
      tier: { type: "string" },
      expire_at: { type: "string" },
    }),
    title: "Remember fact",
    run: (args, dataDir) => {
      sweep(dataDir);
      const result = remember(dataDir, args.text, args.tags ?? [], { tier: args.tier });
      return { ...result, expire_at: result.expire_at ?? "" };
    },
  },
  {
    name: "context_recall",
    description:
      "Recall active, unexpired facts by keyword/bigram match. Every hit renews L2 (sliding TTL, " +
      "LRU) and is excluded once superseded or expired.",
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
        tier: { type: "string" },
        expire_at: { type: "string" },
        score: { type: "number" },
      })),
    }),
    title: "Recall context",
    run: (args, dataDir) => {
      sweep(dataDir);
      return { items: recall(dataDir, args.query, args.limit ?? 3) };
    },
  },
  {
    name: "context_correct",
    description: "Supersede a stored fact with a corrected one; the old fact stops being recalled.",
    parameters: object({
      target: { type: "string", description: "Id of the fact to supersede." },
      text: { type: "string", description: "Corrected fact." },
    }),
    required: ["target", "text"],
    output: object({
      superseded: { type: "string" },
      id: { type: "string" },
      tier: { type: "string" },
    }),
    title: "Correct fact",
    run: (args, dataDir) => correct(dataDir, args.target, args.text),
  },
  {
    name: "context_sweep",
    description:
      "Expire overdue L2/L3 facts (L1 never expires), then report per-tier active counts. " +
      "Expired items stay on disk for audit but stop being recalled.",
    parameters: object({}),
    required: [],
    output: object({
      expired: { type: "integer" },
      expired_ids: arrayOf({ type: "string" }),
      active: { type: "integer" },
      total: { type: "integer" },
      byTier: object({
        L1: { type: "integer" },
        L2: { type: "integer" },
        L3: { type: "integer" },
      }),
    }),
    title: "Sweep expired facts",
    run: (_args, dataDir) => {
      const result = sweep(dataDir);
      return { ...result, byTier: stats(dataDir).byTier };
    },
  },
];

function renderText(name, value) {
  if (name === "context_score") {
    return value.turns
      .map((t) => `${t.kind}(${t.score}) ${t.tier} ${t.role}: ${t.text.slice(0, 40)}`)
      .join("\n");
  }
  if (name === "context_compact") {
    return value.dropped
      ? `Compressed ${value.dropped} turns into: ${value.summary}`
      : "Nothing worth compressing.";
  }
  if (name === "context_remember") {
    return `Remembered as ${value.id} [${value.tier}]${value.expire_at ? ` until ${value.expire_at}` : " (permanent)"}.`;
  }
  if (name === "context_recall") {
    return value.items.length
      ? value.items.map((i) => `${i.id} [${i.tier}] ${i.score}: ${i.text}`).join("\n")
      : "No active facts matched.";
  }
  if (name === "context_correct") {
    return `Superseded ${value.superseded} with ${value.id} (${value.tier}).`;
  }
  if (name === "context_sweep") {
    return `Expired ${value.expired}; active ${value.active}/${value.total} ` +
      `(L1 ${value.byTier.L1}, L2 ${value.byTier.L2}, L3 ${value.byTier.L3}).`;
  }
  return JSON.stringify(value);
}

function build(entry, dataDir) {
  const parameters = { ...entry.parameters };
  if (entry.required && entry.required.length) parameters.required = entry.required;
  return {
    name: entry.name,
    description: entry.description,
    parameters,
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
  sweep(dataDir);
  for (const entry of TOOLS) {
    ctx.tools.register(build(entry, dataDir));
  }
  mark(`registered ${TOOLS.length} tools`);
}
