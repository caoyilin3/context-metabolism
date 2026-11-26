// SPDX-License-Identifier: Apache-2.0
// Context Metabolism — DSH plugin wiring (Cordis + dsh-tools).

import z from "@deepseek-ai/schemastery";
import { defineTool } from "@deepseek-ai/dsh-tools";
import {
  compactTurns,
  correct,
  normalizeTurns,
  recall,
  remember,
} from "./logic.js";

export const name = "context-metabolism";
export const inject = ["tools"];

export const Config = z.object({
  dataDir: z.string().default(""),
});

const TURN_ITEM = {
  type: "object",
  additionalProperties: false,
  properties: {
    role: { type: "string", required: true, description: "user | assistant | system" },
    text: { type: "string", required: true, description: "Turn content." },
  },
};

const TURNS = {
  type: "array",
  required: true,
  description: "Conversation turns in order.",
  items: TURN_ITEM,
};

const stringArray = { type: "array", items: { type: "string" } };

export function apply(ctx, config) {
  const dataDir = config?.dataDir || "";

  ctx.tools.register(defineTool({
    name: "context_score",
    description:
      "Score conversation turns by context value: name/preferences/goals 0.9, corrections 0.8, " +
      "normal 0.5, small talk 0.1. Use before deciding what to keep.",
    parameters: { turns: TURNS },
    output: {
      schema: {
        type: "object",
        additionalProperties: false,
        properties: {
          turns: {
            type: "array",
            items: {
              type: "object",
              additionalProperties: false,
              properties: {
                role: { type: "string" },
                text: { type: "string" },
                score: { type: "number" },
                kind: { type: "string" },
              },
            },
          },
        },
      },
      render: (_args, value) => [{
        type: "text",
        text: value.turns
          .map((t) => `${t.kind}(${t.score}) ${t.role}: ${t.text.slice(0, 40)}`)
          .join("\n"),
      }],
    },
    execute(args) {
      return Promise.resolve({ turns: normalizeTurns(args.turns) });
    },
    presentCall: () => ({ card: "generic", title: "Score context turns", kind: "other" }),
  }));

  ctx.tools.register(defineTool({
    name: "context_compact",
    description:
      "Compress the oldest contiguous low-value chatter into one summary line, leaving recent " +
      "turns untouched. Deterministic; does not call a model.",
    parameters: {
      turns: TURNS,
      keepRecent: { type: "integer", description: "Recent turns to keep verbatim (default 2)." },
    },
    output: {
      schema: {
        type: "object",
        additionalProperties: false,
        properties: {
          summary: { type: "string" },
          kept: { type: "array", items: { type: "string" } },
          dropped: { type: "integer" },
        },
      },
      render: (_args, value) => [{
        type: "text",
        text: value.dropped
          ? `Compressed ${value.dropped} turns into: ${value.summary}`
          : "Nothing worth compressing.",
      }],
    },
    execute(args) {
      return Promise.resolve(compactTurns(args.turns, args.keepRecent ?? 2));
    },
    presentCall: () => ({ card: "generic", title: "Compact context", kind: "other" }),
  }));

  ctx.tools.register(defineTool({
    name: "context_remember",
    description: "Persist a durable fact (name, preference, goal) so it can be recalled later.",
    parameters: {
      text: { type: "string", required: true, description: "The fact to remember." },
      tags: { ...stringArray, description: "Optional tags." },
    },
    output: {
      schema: {
        type: "object",
        additionalProperties: false,
        properties: {
          id: { type: "string" },
          status: { type: "string" },
        },
      },
      render: (_args, value) => [{ type: "text", text: `Remembered as ${value.id}.` }],
    },
    execute(args) {
      return Promise.resolve(remember(dataDir, args.text, args.tags ?? []));
    },
    presentCall: () => ({ card: "generic", title: "Remember fact", kind: "other" }),
  }));

  ctx.tools.register(defineTool({
    name: "context_recall",
    description: "Recall active facts matching a query; superseded facts are excluded.",
    parameters: {
      query: { type: "string", required: true, description: "Keywords or question." },
      limit: { type: "integer", description: "Max results (default 3)." },
    },
    output: {
      schema: {
        type: "object",
        additionalProperties: false,
        properties: {
          items: {
            type: "array",
            items: {
              type: "object",
              additionalProperties: false,
              properties: {
                id: { type: "string" },
                text: { type: "string" },
                status: { type: "string" },
              },
            },
          },
        },
      },
      render: (_args, value) => [{
        type: "text",
        text: value.items.length
          ? value.items.map((i) => `${i.id}: ${i.text}`).join("\n")
          : "No active facts matched.",
      }],
    },
    execute(args) {
      return Promise.resolve({ items: recall(dataDir, args.query, args.limit ?? 3) });
    },
    presentCall: () => ({ card: "generic", title: "Recall context", kind: "other" }),
  }));

  ctx.tools.register(defineTool({
    name: "context_correct",
    description: "Supersede a stored fact with a corrected one; the old fact stops being recalled.",
    parameters: {
      target: { type: "string", required: true, description: "Id of the fact to supersede." },
      text: { type: "string", required: true, description: "Corrected fact." },
    },
    output: {
      schema: {
        type: "object",
        additionalProperties: false,
        properties: {
          superseded: { type: "string" },
          id: { type: "string" },
        },
      },
      render: (_args, value) => [{
        type: "text",
        text: `Superseded ${value.superseded} with ${value.id}.`,
      }],
    },
    execute(args) {
      return Promise.resolve(correct(dataDir, args.target, args.text));
    },
    presentCall: () => ({ card: "generic", title: "Correct fact", kind: "other" }),
  }));
}
