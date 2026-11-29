// SPDX-License-Identifier: Apache-2.0
// Local lexical vectors: CJK character bigrams + ASCII words + synonym expansion,
// scored by cosine similarity. No model, no dependencies.

const ALIASES = {
  "论文": ["paper", "文章", "writing"],
  "文章": ["论文", "paper"],
  "项目": ["project", "工程", "课题"],
  "工程": ["项目", "project"],
  "专利": ["patent", "知识产权"],
  "目标": ["goal", "计划"],
  "计划": ["目标", "plan"],
  "模型": ["model", "算法"],
  "数据": ["data", "数据集"],
};

const PUNCT = /[\s，。！？、；：,.!?;:"'“”‘’()（）[\]【】<>《》/\\|`~@#$%^&*+=_-]+/;

export function normalize(text) {
  return String(text ?? "").toLowerCase().replace(PUNCT, " ").trim();
}

export function tokens(text) {
  const normalized = normalize(text);
  const out = [];
  const words = normalized.split(/\s+/).filter(Boolean);
  for (const word of words) {
    if (/^[a-z0-9]+$/.test(word)) {
      out.push(word);
      continue;
    }
    // CJK: use bigrams so single characters like "的" don't create matches
    const chars = [...word];
    if (chars.length === 1) out.push(chars[0]);
    for (let i = 0; i + 1 < chars.length; i += 1) out.push(chars[i] + chars[i + 1]);
  }
  for (const [key, values] of Object.entries(ALIASES)) {
    if (normalized.includes(key)) {
      for (const value of values) out.push(value);
    }
  }
  return out;
}

export function vector(text) {
  const counts = new Map();
  for (const token of tokens(text)) {
    counts.set(token, (counts.get(token) ?? 0) + 1);
  }
  return counts;
}

export function cosine(a, b) {
  if (!a.size || !b.size) return 0;
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (const [token, count] of a) {
    na += count * count;
    const other = b.get(token);
    if (other) dot += count * other;
  }
  for (const count of b.values()) nb += count * count;
  return dot / (Math.sqrt(na) * Math.sqrt(nb));
}

export function similarity(query, text) {
  const q = normalize(query);
  const t = normalize(text);
  if (!q || !t) return 0;
  // Exact phrase is the strongest signal.
  if (q.length >= 2 && t.includes(q)) return 0.95;

  const qv = vector(query);
  const tv = vector(text);
  // Asymmetric coverage: how much of the query the text covers. Alias hits
  // (paper→论文, 工程→项目) must not be diluted by a long memory text.
  let hit = 0;
  for (const token of qv.keys()) {
    if (tv.has(token)) hit += 1;
  }
  const coverage = qv.size ? hit / qv.size : 0;
  return Math.max(cosine(qv, tv), coverage * 0.85);
}

export const SEARCH_THRESHOLD = 0.15;
