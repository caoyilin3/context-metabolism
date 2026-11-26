# 接入指南（宿主：kg_metabolism）

`drop-in/` 只包含三个新模块和工具。要让流水线真正用上它们，需要在核心文件里加下面 4 处接线。
每处都是独立改动，可以逐条应用。

## 1. 规则优先分类（`kgm/pipeline.py`）

```python
from .rules import build_rule_item, classify_by_rules

# 第一遍循环里，原来是直接 extractor.extract(article)
rule_kind = classify_by_rules(article)
if rule_kind is not None:
    extraction = Extraction(
        source_id=str(article.get("id", "")),
        items=[build_rule_item(article, rule_kind)],
    )
    result.rules_hit += 1
else:
    extraction = extractor.extract(article)
```

## 2. 纠错匹配（`kgm/kernel.py`）

在 `KnowledgeBase` 里新增（或替换原来的 `find_fake_by_text`）：

```python
def find_fake_for_correction(self, text, threshold=0.45):
    target = normalize_claim(text)
    if not target:
        return None
    best_id, best_score = None, 0.0
    for item in self.engine.list_by_type("fake_science", include_hidden=True):
        for candidate in (item.title, item.content):
            normalized = normalize_claim(candidate)
            if not normalized:
                continue
            ratio = difflib.SequenceMatcher(None, target, normalized).ratio()
            grams = {normalized[i:i + 2] for i in range(len(normalized) - 1)}
            overlap = (sum(1 for g in grams if g in target) / len(grams)) if grams else 0.0
            score = max(ratio, overlap)
            if score > best_score:
                best_id, best_score = item.id, score
    return best_id if best_score >= threshold else None
```

第二遍处理纠错时，先判断目标是否已经下架，避免二次取代：

```python
if target is not None:
    existing = kb.engine.get(target)
    if existing is not None and existing.status.value != "active":
        result.warnings.append(f"{target} 已被 {existing.superseded_by} 纠正过；本条独立保留")
        target = None
added = kb.add(item, article, corrects=target)
```

## 3. 三元组抽取（`kgm/extractor.py`）

```python
TRIPLE_PROMPT = """你是事实抽取器。请提取以下文本中的核心事实三元组（主体，关系，客体）。
只输出 JSON：{"triples":[{"subject":"主体","relation":"关系","object":"客体"}]}
不要解释、不要思考过程、不要 Markdown；没有可提取的事实时输出 {"triples":[]}。"""
```

`triples_to_extraction()` 需要兼容两种返回：

```python
if isinstance(triple, dict):
    subject, relation, obj = triple.get("subject"), triple.get("relation"), triple.get("object")
elif isinstance(triple, (list, tuple)) and len(triple) >= 3:
    subject, relation, obj = triple[0], triple[1], triple[2]
```

## 4. 运行锁（`kgm/pipeline.py` + `main.py`）

```python
from .lock import RunLock

def run(config, source, **kwargs):
    config.ensure_dirs()
    with RunLock(config.data_dir / ".run.lock"):
        return _run(config, source, **kwargs)
```

CLI 捕获并跳过：

```python
from kgm.lock import RunLockedError

except RunLockedError as exc:
    print(f"⏭️ {exc}")
    return 5
```

## 5. 可选：兼容任意模型（`kgm/llm.py`）

两个要点：

- `prefill` 只在配置了 `LLM_PREFILL` 时发送；收到 400 unknown-field 时自动关闭并重试；
- 返回内容统一剥离 `<think>…</think>`。

```python
if prefill and self._prefill_supported:
    payload["prefill"] = prefill

# 400 且提到 prefill/unknown/unrecognized 时：
self._prefill_supported = False
self.stats["prefill_disabled"] += 1
continue
```

## 验证

```powershell
cd D:\kg_metabolism
python -m unittest discover -s tests
python tools\compat_check.py     # 三种端点风格
python tools\context_demo.py     # 上下文记忆
```
