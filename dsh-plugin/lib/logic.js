// SPDX-License-Identifier: Apache-2.0
// Context Metabolism — pure logic (no DSH imports, unit-testable).

import fs from "node:fs";
import path from "node:path";
import os from "node:os";

export const HIGH_VALUE_KEYWORDS = [
  "我叫", "我的名字", "我是", "我偏好", "我喜欢", "我正在", "我的目标",
  "我在做", "记住", "项目叫", "论文", "研究方向", "我的项目",
];
export const LOW_VALUE_KEYWORDS = [
  "你好", "您好", "谢谢", "哈哈", "在吗", "天气", "吃了", "早安", "晚安",
  "再见", "随便聊聊", "无聊",
];
export const CORRECTION_KEYWORDS = ["说错了", "刚才说错", "更正", "纠正", "改一下", "收回刚才"];

export function scoreText(text) {
  const value = String(text ?? "");
  if (CORRECTION_KEYWORDS.some((k) => value.includes(k))) return { score: 0.8, kind: "correction" };
  if (HIGH_VALUE_KEYWORDS.some((k) => value.includes(k))) return { score: 0.9, kind: "high" };
  if (LOW_VALUE_KEYWORDS.some((k) => value.includes(k))) return { score: 0.1, kind: "low" };
  if (/(报错|Error|Exception|Traceback)/.test(value)) return { score: 0.2, kind: "low" };
  return { score: 0.5, kind: "normal" };
}

export function normalizeTurns(raw) {
  if (!Array.isArray(raw)) throw new Error("turns must be an array");
  return raw.map((turn, index) => {
    const role = String(turn?.role ?? "").trim();
    const text = String(turn?.text ?? "").trim();
    if (!role || !text) throw new Error(`turns[${index}] requires role and text`);
    const { score, kind } = scoreText(text);
    return { role, text, score, kind };
  });
}

/** 找到最长的连续低价值/普通片段（保留最近 keepRecent 条不动）。 */
export function findCompactionBlock(turns, keepRecent = 2) {
  const end = Math.max(0, turns.length - Math.max(0, keepRecent));
  const candidates = turns.slice(0, end);
  let bestStart = -1;
  let bestLen = 0;
  let start = null;
  for (let i = 0; i < candidates.length; i += 1) {
    const compactable = candidates[i].kind === "low" || candidates[i].kind === "normal";
    if (compactable && start === null) start = i;
    if ((!compactable || i === candidates.length - 1) && start !== null) {
      const stop = compactable ? i + 1 : i;
      if (stop - start > bestLen) {
        bestStart = start;
        bestLen = stop - start;
      }
      start = null;
    }
  }
  return bestLen >= 2 ? { start: bestStart, length: bestLen } : null;
}

export function compactTurns(rawTurns, keepRecent = 2) {
  const turns = normalizeTurns(rawTurns);
  const block = findCompactionBlock(turns, keepRecent);
  if (!block) {
    return { summary: "", kept: turns.map((t) => `${t.role}: ${t.text}`), dropped: 0 };
  }
  const summary = `日常闲聊 ${block.length} 条`;
  const kept = [
    ...turns.slice(0, block.start).map((t) => `${t.role}: ${t.text}`),
    `system: ${summary}`,
    ...turns.slice(block.start + block.length).map((t) => `${t.role}: ${t.text}`),
  ];
  return { summary, kept, dropped: block.length };
}

export function defaultDataDir() {
  return path.join(os.homedir(), ".dsh", "storages", "context-metabolism");
}

export function storePath(dataDir) {
  return path.join(dataDir || defaultDataDir(), "context.json");
}

export function loadStore(dataDir) {
  const file = storePath(dataDir);
  try {
    const parsed = JSON.parse(fs.readFileSync(file, "utf8"));
    return { items: Array.isArray(parsed.items) ? parsed.items : [] };
  } catch {
    return { items: [] };
  }
}

export function saveStore(dataDir, store) {
  const file = storePath(dataDir);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(store, null, 2), "utf8");
  fs.renameSync(tmp, file);
}

export function nextId(store) {
  return `ctx-${Date.now().toString(36)}-${(store.items.length + 1).toString(36)}`;
}

export function remember(dataDir, text, tags = []) {
  const store = loadStore(dataDir);
  const id = nextId(store);
  store.items.push({
    id,
    text: String(text).trim(),
    tags: Array.isArray(tags) ? tags.map(String) : [],
    status: "active",
    superseded_by: null,
    created_at: new Date().toISOString(),
    expire_at: null,
  });
  saveStore(dataDir, store);
  return { id, status: "active" };
}

export function queryTokens(query) {
  const value = String(query ?? "").trim();
  if (!value) return [];
  const spaced = value.split(/\s+/).filter(Boolean);
  if (spaced.length > 1) return spaced;
  const grams = [];
  for (let i = 0; i + 1 < value.length; i += 1) grams.push(value.slice(i, i + 2));
  return grams.length ? grams : [value];
}

export function recall(dataDir, query, limit = 3) {
  const store = loadStore(dataDir);
  const tokens = queryTokens(query);
  const now = Date.now();
  const ranked = [];
  for (const item of store.items) {
    if (item.status !== "active") continue;
    if (item.expire_at && Date.parse(item.expire_at) < now) continue;
    const hits = tokens.filter((t) => item.text.includes(t)).length;
    if (hits > 0) ranked.push({ item, hits });
  }
  ranked.sort((a, b) => b.hits - a.hits);
  return ranked.slice(0, limit).map(({ item }) => ({ id: item.id, text: item.text, status: item.status }));
}

export function correct(dataDir, target, text) {
  const store = loadStore(dataDir);
  const old = store.items.find((item) => item.id === target);
  if (!old) throw new Error(`unknown context id: ${target}`);
  const id = nextId(store);
  store.items.push({
    id,
    text: String(text).trim(),
    tags: [],
    status: "active",
    superseded_by: null,
    created_at: new Date().toISOString(),
    expire_at: null,
  });
  old.status = "superseded";
  old.superseded_by = id;
  saveStore(dataDir, store);
  return { superseded: target, id };
}
