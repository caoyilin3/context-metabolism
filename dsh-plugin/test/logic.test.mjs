// SPDX-License-Identifier: Apache-2.0
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { similarity } from "../lib/semantic.js";
import {
  compactTurns,
  correct,
  queryTokens,
  recall,
  remember,
  scoreText,
  suggestTier,
  sweep,
  DEFAULT_L2_DAYS,
} from "../lib/logic.js";

function tempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "cm-test-"));
}

test("scores and tier suggestion", () => {
  assert.equal(scoreText("我叫曹译霖，正在写知识代谢论文").kind, "high");
  assert.equal(scoreText("今天天气不错").kind, "low");
  assert.equal(suggestTier("我叫曹译霖，正在写知识代谢论文"), "L1");
  assert.equal(suggestTier("项目这周要交初稿"), "L2");
  assert.equal(suggestTier("今天天气不错"), "L3");
});

test("remember assigns tier-specific expiry", () => {
  const dir = tempDir();
  const l1 = remember(dir, "我叫曹译霖，正在写论文");
  const l2 = remember(dir, "项目这周要交初稿");
  const l3 = remember(dir, "今天天气不错");

  assert.equal(l1.tier, "L1");
  assert.equal(l1.expire_at, null);
  assert.equal(l2.tier, "L2");
  assert.ok(l2.expire_at);
  assert.equal(l3.tier, "L3");
  assert.ok(l3.expire_at);
});

test("force tier overrides the heuristic", () => {
  const dir = tempDir();
  const result = remember(dir, "今天天气不错", [], { tier: "L1" });
  assert.equal(result.tier, "L1");
  assert.equal(result.expire_at, null);
});

test("recall renews L2 (sliding TTL) and bumps hits", () => {
  const dir = tempDir();
  const item = remember(dir, "项目这周要交初稿", [], { tier: "L2" });
  const file = path.join(dir, "context.json");
  const store = JSON.parse(fs.readFileSync(file, "utf8"));
  store.items[0].expire_at = new Date(Date.now() + 1000).toISOString();
  fs.writeFileSync(file, JSON.stringify(store, null, 2));

  const hits = recall(dir, "初稿");
  assert.equal(hits.length, 1);
  assert.equal(hits[0].id, item.id);

  const after = JSON.parse(fs.readFileSync(file, "utf8")).items[0];
  assert.equal(after.hits, 1);
  assert.ok(Date.parse(after.expire_at) > Date.now() + (DEFAULT_L2_DAYS - 1) * 86400_000);
});

test("sweep expires overdue L3 but not L1", () => {
  const dir = tempDir();
  const l1 = remember(dir, "我叫曹译霖，正在写论文");
  const l3 = remember(dir, "今天天气不错");
  const file = path.join(dir, "context.json");
  const store = JSON.parse(fs.readFileSync(file, "utf8"));
  for (const item of store.items) {
    if (item.id === l3.id) item.expire_at = new Date(Date.now() - 1000).toISOString();
  }
  fs.writeFileSync(file, JSON.stringify(store, null, 2));

  const result = sweep(dir);
  assert.equal(result.expired, 1);
  assert.deepEqual(result.expired_ids, [l3.id]);
  assert.equal(recall(dir, "天气").length, 0);
  assert.equal(recall(dir, "论文").length, 1);
});

test("correct keeps the old tier and excludes the old fact", () => {
  const dir = tempDir();
  const first = remember(dir, "我叫曹译霖，正在写知识代谢论文");
  const second = correct(dir, first.id, "我是在写知识代谢的专利");
  assert.equal(second.tier, "L1");
  assert.equal(recall(dir, "专利").length, 1);
  assert.equal(recall(dir, "论文").length, 0);
});

test("compacts oldest low-value block and keeps recent turns", () => {
  const turns = [
    { role: "user", text: "你好" },
    { role: "user", text: "今天天气不错" },
    { role: "user", text: "中午吃了面条" },
    { role: "user", text: "晚上看电影" },
  ];
  const result = compactTurns(turns, 2);
  assert.equal(result.dropped, 2);
  assert.equal(result.summary, "日常闲聊 2 条");
  assert.ok(result.kept.some((line) => line.includes("中午吃了面条")));
});

test("queryTokens handles Chinese without spaces", () => {
  assert.deepEqual(queryTokens("知识代谢"), ["知识", "识代", "代谢"]);
  assert.deepEqual(queryTokens("KGM 项目"), ["KGM", "项目"]);
});

test("semantic recall: synonyms and unrelated queries", () => {
  const dir = tempDir();
  remember(dir, "项目这周要交初稿");
  remember(dir, "我正在写知识代谢论文");

  assert.ok(recall(dir, "工程").some((i) => i.text.includes("项目")));
  assert.ok(recall(dir, "paper").some((i) => i.text.includes("论文")));
  assert.equal(recall(dir, "股票行情").length, 0);
  assert.ok(similarity("论文", "我正在写知识代谢论文") > 0.9);
});
