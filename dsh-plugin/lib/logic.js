// SPDX-License-Identifier: Apache-2.0
// Context Metabolism — pure logic (no DSH imports, unit-testable).
//
// Three tiers:
//   L1  permanent  — identity, goals, core settings; never evicted
//   L2  working    — project state / recent plans; sliding TTL (default 90 days),
//                    every recall renews it (LRU)
//   L3  transient  — chatter, weather, small talk; fixed 7-day TTL

import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { similarity, SEARCH_THRESHOLD } from "./semantic.js";

export const HIGH_VALUE_KEYWORDS = [
  "我叫", "我的名字", "我是", "我偏好", "我喜欢", "我正在", "我的目标",
  "我在做", "记住", "项目叫", "论文", "研究方向", "我的项目",
];
export const LOW_VALUE_KEYWORDS = [
  "你好", "您好", "谢谢", "哈哈", "在吗", "天气", "吃了", "早安", "晚安",
  "再见", "随便聊聊", "无聊",
];
export const CORRECTION_KEYWORDS = ["说错了", "刚才说错", "更正", "纠正", "改一下", "收回刚才"];

export const TIERS = ["L1", "L2", "L3"];
export const DEFAULT_L2_DAYS = 90;
export const DEFAULT_L3_DAYS = 7;

export function scoreText(text) {
  const value = String(text ?? "");
  if (CORRECTION_KEYWORDS.some((k) => value.includes(k))) return { score: 0.8, kind: "correction" };
  if (HIGH_VALUE_KEYWORDS.some((k) => value.includes(k))) return { score: 0.9, kind: "high" };
  if (LOW_VALUE_KEYWORDS.some((k) => value.includes(k))) return { score: 0.1, kind: "low" };
  if (/(报错|Error|Exception|Traceback)/.test(value)) return { score: 0.2, kind: "low" };
  return { score: 0.5, kind: "normal" };
}

/** Rule-based tier suggestion: high/correction → L1, normal → L2, low → L3. */
export function suggestTier(text) {
  const { kind } = scoreText(text);
  if (kind === "high" || kind === "correction") return "L1";
  if (kind === "low") return "L3";
  return "L2";
}

export function normalizeTurns(raw) {
  if (!Array.isArray(raw)) throw new Error("turns must be an array");
  return raw.map((turn, index) => {
    const role = String(turn?.role ?? "").trim();
    const text = String(turn?.text ?? "").trim();
    if (!role || !text) throw new Error(`turns[${index}] requires role and text`);
    const { score, kind } = scoreText(text);
    const tier = kind === "high" || kind === "correction" ? "L1" : kind === "low" ? "L3" : "L2";
    return { role, text, score, kind, tier };
  });
}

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

function normalizeItem(item) {
  const tier = TIERS.includes(item.tier) ? item.tier : "L1";
  return {
    id: item.id,
    text: item.text,
    tags: Array.isArray(item.tags) ? item.tags : [],
    tier,
    status: item.status ?? "active",
    superseded_by: item.superseded_by ?? null,
    created_at: item.created_at ?? new Date().toISOString(),
    last_used_at: item.last_used_at ?? item.created_at ?? new Date().toISOString(),
    expire_at: item.expire_at ?? null,
    hits: Number.isFinite(item.hits) ? item.hits : 0,
  };
}

export function loadStore(dataDir) {
  try {
    const parsed = JSON.parse(fs.readFileSync(storePath(dataDir), "utf8"));
    return { items: Array.isArray(parsed.items) ? parsed.items.map(normalizeItem) : [] };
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

export function tierPolicy(tier, l2Days = DEFAULT_L2_DAYS, l3Days = DEFAULT_L3_DAYS) {
  if (tier === "L1") return { ttlDays: null };
  if (tier === "L3") return { ttlDays: l3Days };
  return { ttlDays: l2Days };
}

function expiryFor(tier, from, l2Days = DEFAULT_L2_DAYS, l3Days = DEFAULT_L3_DAYS) {
  const { ttlDays } = tierPolicy(tier, l2Days, l3Days);
  if (ttlDays === null) return null;
  return new Date(from.getTime() + ttlDays * 86400_000).toISOString();
}

export function remember(dataDir, text, tags = [], options = {}) {
  const store = loadStore(dataDir);
  const tier = TIERS.includes(options.tier) ? options.tier : suggestTier(text);
  const now = new Date();
  const id = nextId(store);
  const item = {
    id,
    text: String(text).trim(),
    tags: Array.isArray(tags) ? tags.map(String) : [],
    tier,
    status: "active",
    superseded_by: null,
    created_at: now.toISOString(),
    last_used_at: now.toISOString(),
    expire_at: expiryFor(tier, now, options.l2Days, options.l3Days),
    hits: 0,
  };
  store.items.push(item);
  saveStore(dataDir, store);
  return { id, status: "active", tier, expire_at: item.expire_at };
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

function isExpired(item, now) {
  return Boolean(item.expire_at) && Date.parse(item.expire_at) < now;
}

/** Recall active, unexpired facts; every hit renews L2 (LRU) and bumps `hits`. */
export function recall(dataDir, query, limit = 3, options = {}) {
  const store = loadStore(dataDir);
  const now = Date.now();
  const hits = [];
  for (const item of store.items) {
    if (item.status !== "active") continue;
    if (isExpired(item, now)) continue;
    const score = similarity(query, item.text);
    if (score >= SEARCH_THRESHOLD) hits.push({ item, score });
  }
  hits.sort((a, b) => b.score - a.score || b.item.hits - a.item.hits);
  const chosen = hits.slice(0, limit);

  if (chosen.length) {
    const nowDate = new Date();
    for (const { item } of chosen) {
      item.hits += 1;
      item.last_used_at = nowDate.toISOString();
      // L2 is sliding: a recall extends its life; L1/L3 keep their own rules.
      if (item.tier === "L2") {
        item.expire_at = expiryFor("L2", nowDate, options.l2Days, options.l3Days);
      }
    }
    saveStore(dataDir, store);
  }
  return chosen.map(({ item, score }) => ({
    id: item.id,
    text: item.text,
    status: item.status,
    tier: item.tier,
    expire_at: item.expire_at ?? "",
    score: Number(score.toFixed(3)),
  }));
}

export function correct(dataDir, target, text) {
  const store = loadStore(dataDir);
  const old = store.items.find((item) => item.id === target);
  if (!old) throw new Error(`unknown context id: ${target}`);
  const now = new Date();
  const id = nextId(store);
  const item = {
    id,
    text: String(text).trim(),
    tags: [],
    tier: old.tier,
    status: "active",
    superseded_by: null,
    created_at: now.toISOString(),
    last_used_at: now.toISOString(),
    expire_at: expiryFor(old.tier, now),
    hits: 0,
  };
  store.items.push(item);
  old.status = "superseded";
  old.superseded_by = id;
  saveStore(dataDir, store);
  return { superseded: target, id, tier: old.tier };
}

/** Mark expired items so they stop being recalled; keeps them for audit. */
export function sweep(dataDir) {
  const store = loadStore(dataDir);
  const now = Date.now();
  const expired = [];
  for (const item of store.items) {
    if (item.status === "active" && isExpired(item, now)) {
      item.status = "expired";
      expired.push(item.id);
    }
  }
  if (expired.length) saveStore(dataDir, store);
  const active = store.items.filter((i) => i.status === "active" && !isExpired(i, now)).length;
  return { expired: expired.length, expired_ids: expired, active, total: store.items.length };
}

export function stats(dataDir) {
  const store = loadStore(dataDir);
  const now = Date.now();
  const byTier = { L1: 0, L2: 0, L3: 0 };
  for (const item of store.items) {
    if (item.status !== "active" || isExpired(item, now)) continue;
    byTier[item.tier] = (byTier[item.tier] ?? 0) + 1;
  }
  return {
    total: store.items.length,
    active: store.items.filter((i) => i.status === "active" && !isExpired(i, now)).length,
    byTier,
  };
}
