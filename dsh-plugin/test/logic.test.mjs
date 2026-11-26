// SPDX-License-Identifier: Apache-2.0
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  compactTurns,
  correct,
  queryTokens,
  recall,
  remember,
  scoreText,
} from "../lib/logic.js";

function tempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "cm-test-"));
}

test("scores high / low / correction / normal", () => {
  assert.equal(scoreText("我叫曹译霖，正在写知识代谢论文").kind, "high");
  assert.equal(scoreText("今天天气不错").kind, "low");
  assert.equal(scoreText("刚才说错了，是在写专利").kind, "correction");
  assert.equal(scoreText("接口参数是 timeout").kind, "normal");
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

test("no compaction when nothing low-value", () => {
  const result = compactTurns([{ role: "user", text: "我叫A，正在写论文" }], 2);
  assert.equal(result.dropped, 0);
});

test("remember / recall / correct excludes superseded", () => {
  const dir = tempDir();
  const first = remember(dir, "我叫曹译霖，正在写知识代谢论文");
  assert.ok(recall(dir, "知识代谢").length > 0);

  const second = correct(dir, first.id, "我是在写知识代谢的专利");
  assert.ok(recall(dir, "专利").length > 0);
  assert.equal(recall(dir, "论文").length, 0);
  assert.equal(second.superseded, first.id);
});

test("queryTokens handles Chinese without spaces", () => {
  assert.deepEqual(queryTokens("知识代谢"), ["知识", "识代", "代谢"]);
  assert.deepEqual(queryTokens("KGM 项目"), ["KGM", "项目"]);
});
