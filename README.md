# kg_metabolism —— 让知识库真的「新陈代谢」

用**本地部署的 DeepSeek V4 轻量版**（OpenAI 兼容端点）从新闻/科普文本里抽出可管理的知识条目，
交给 [`knowledge_graph`](../knowledge_graph_clean) 内核做生命周期管理：

| 类别 | 内核类型 | 生命周期 | 到期动作 |
| --- | --- | --- | --- |
| 新闻 | `news` | 7 天 | 物理删除 |
| 知识 | `science` | 永久 | 无 |
| 错误信息 | `fake_science` | 直到被纠正 | **下架保留**（可追溯） |
| 纠错 | `supplement` | 永久 | 建立纠错链 |

上游负责"抽"，内核负责"活"，这里负责把两者接起来并跑通。

## 30 秒（不需要模型）

```bash
cd D:\kg_metabolism
python main.py demo
```

```
文章 12 篇 → 条目 12 条（{'news': 6, 'knowledge': 2, 'misinformation': 2, 'correction': 2}）
入库：新增 12，重复 0，已清理跳过 0，失败 0
纠错链：建立 2，未匹配 0
清理：删除 2，下架 0，过期 0
本次代谢：处理 4 / 新增 12（0.3333）
库内现状：总 10 / 活跃 8
```

## 接本地模型

### 1. 找到本地端点

```bash
python main.py discover
```

会扫描 Ollama(11434)、LM Studio(1234)、vLLM(8000)、llama.cpp(8080)、
text-generation-webui(5000)、LocalAI(8081)、Jan(1337)、Xinference(9997)、SGLang(30000)，
列出每个端点可用的模型，并直接给出建议配置：

```
[Ollama] http://127.0.0.1:11434/v1/chat/completions  (12.3 ms)
   - deepseek-v4-flash
   - qwen2.5:7b
   建议：LLM_BASE_URL=http://127.0.0.1:11434/v1
         LLM_MODEL=deepseek-v4-flash
```

### 2. 写进 `.env`

```bash
copy .env.example .env
```

```ini
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_MODEL=deepseek-v4-flash
LLM_API_KEY=            # 本地通常留空
```

### 3. 自检并运行

```bash
python main.py check                 # 端点是否可达、模型是否存在
python main.py run                   # 抽取 samples/articles.jsonl
python main.py run --source 我的新闻.jsonl
python main.py run --dry-run         # 清理只预演
python main.py run --no-cleanup      # 只入库不清理
```

`check` 会区分**本地**与**远程**：本地端点不要求 Key；远程端点才要求。
模型名写错时，客户端会从 `/models` 里自动挑一个可用模型重试并打印告警，不会静默失败。

### 各运行时的典型配置

| 运行时 | 启动 | `.env` |
| --- | --- | --- |
| Ollama | `ollama serve` + `ollama pull <model>` | `LLM_BASE_URL=http://127.0.0.1:11434/v1` |
| vLLM | `vllm serve <model> --port 8000` | `LLM_BASE_URL=http://127.0.0.1:8000/v1` |
| LM Studio | 打开 Local Server | `LLM_BASE_URL=http://127.0.0.1:1234/v1` |
| llama.cpp | `llama-server -m model.gguf --port 8080` | `LLM_BASE_URL=http://127.0.0.1:8080/v1` |
| 远程 DeepSeek | — | `LLM_BASE_URL=https://api.deepseek.com/v1` + `LLM_API_KEY=sk-...` |

## 常用命令

| 命令 | 作用 |
| --- | --- |
| `python main.py demo` | 离线样例跑完整流程（每次重置库，保证可复现） |
| `python main.py discover` | 扫描本地模型服务 |
| `python main.py check` | 检查端点 / 模型 / 内核 / 路径 |
| `python main.py run --source X` | 用模型抽取并入库 |
| `python main.py run --offline` | 用离线样本代替模型 |
| `python main.py status` | 看活跃条目、错误信息、纠错链、完整性 |
| `python main.py cleanup [--dry-run]` | 执行/预演清理 |

## 输入格式（JSONL）

```json
{"id": "art-001", "title": "标题", "content": "正文", "source": "来源", "url": "https://...", "published_at": "2026-11-20"}
```

`published_at` 决定新闻的过期时间（7 天后）；写成 `2026-10-01` 的旧新闻会在下一次清理中被删除。
也支持 `.json`（数组或 `{"articles": [...]}`）和 `.txt`（整篇当一个条目）。

## 分类策略：规则优先，模型只抽三元组

1.5B 模型判四类不可靠（实测 4/4 全判成 knowledge），所以类型交给确定性规则：

```python
MISINFORMATION_KEYWORDS = ["网传", "据说", "谣言", "不实"]
CORRECTION_KEYWORDS = ["辟谣", "澄清", "更正", "声明"]
```

流程：

```
文章 → 命中 CORRECTION 关键词？ → correction（优先，辟谣文里常同时有“网传”）
     → 命中 MISINFORMATION？   → misinformation
     → 都没命中                → 1.5B 抽三元组（主体，关系，客体）
                                → news（含“研究/论文/原理”则 knowledge）
```

模型提示词：

> 请提取以下文本中的核心事实三元组（主体，关系，客体）。

输出 `{"triples":[{"subject":"…","relation":"…","object":"…"}]}`；
兼容 `["主体","关系","客体"]` 的数组写法。

## 闭环验证

```bash
python main.py run --source samples/loop_full.jsonl --data data/loop-full
```

4 篇文章（2 条走规则、2 条走模型）：

```
文章 4 篇 → 条目 4 条（{'misinformation': 1, 'correction': 1, 'news': 2}）
纠错链：建立 1，未匹配 0
清理：删除 1，下架 0，过期 0
本次代谢：处理 2 / 新增 4（0.5）
库内现状：总 3 / 活跃 2
```

库里的实际状态：

```
fake_science  deprecated  「网传A公司破产」 → superseded_by=supplement-…
supplement    active      「辟谣：A公司运营正常」 → corrects=fake_science-…
news          active      「阿里云开源 Qwen4 系列模型」
```

即：谣言被辟谣自动下架、纠错链双向可查、旧新闻（10-01）被清理、新新闻保留。

## 上下文记忆（对话场景）

`kgm/context.py` 把同一套生命周期用到**对话上下文**上：

| 能力 | 做法 |
| --- | --- |
| 价值打分 | 规则打分：高价值 0.9（名字/偏好/目标）、低价值 0.1（寒暄/天气/吃了）、普通 0.5、纠错 0.8 |
| 低价值压缩 | 只压“低价值且较老”的连续片段，最近几轮不动；优先调模型写一句摘要，失败则用确定性兜底 |
| 超预算淘汰 | 按「低价值优先、同分旧的先走」淘汰；高价值事实已在内核里，可召回 |
| 纠错替换 | “刚才说错了”把上一条高价值信息标 `superseded`，从窗口剔除，并在内核里置 `deprecated` |
| 动态召回 | `recall(query)` 查内核，只返回 `active` 且未过期的条目 |

演示：

```bash
python tools/context_demo.py          # 规则摘要（快）
python tools/context_demo.py --llm    # 尝试用本地 1.5B 写摘要
```

实测输出（`output/context-demo/report.txt`）：

```
t1 low 0.1 你好呀
t2 high 0.9 我叫曹译霖，正在写知识代谢的论文
t3 low 0.1 今天天气不错
t4 low 0.1 中午吃了面条
窗口 token：22 / 预算 18（需要压缩：True）
压缩结果：日常闲聊 2 条           # 22 → 20
用户纠正：刚才说错了，我是在写知识代谢的专利
纠正后上下文：t2 已被剔除（内核里 deprecated）
淘汰出窗口：['你好呀', '晚上看了会儿电影', '好的，记下了', '刚才说错了…']
问：KGM  → 1 条  context-…「我的项目叫 KGM」active
问：专利 → 1 条  context-…「…专利」active
问：论文 → 0 条  （旧说法已 deprecated，不再召回）
```

> 1.5B 写摘要会跑偏（实测 18.2s、147 字、无视“只输出一句”），所以默认走确定性兜底；
> 换 7B / 云端 API（C 方案）后同一路径会自动使用模型摘要。

## 关键设计


- **规则优先**：关键词命中直接定性，模型只负责抽事实三元组，避免 1.5B 分类不可靠。
- **纠错链**：`corrects_hint` 用「字面相似 + 双字片段重合」匹配（≥0.45），
  命中后 `engine.add(..., corrects=fake_id)`，内核自动下架并保留反向指针。
- **保质期**：`valid_until` 会缩短 `expire_at`（"11 月 25 日停服"按 11-25 过期，而不是默认 7 天）。
- **墓碑**：被清理的条目 id 记到 `data/tombstones.json`，重跑不会"删了又灌"。
- **本地优先**：默认连本地端点；本地不需要 Key；连不上会直接报端点地址，不假装跑通。
- **C 方案留作最终验证**：接 7B / 云端 API 跑同一批数据，对比规则+1.5B 的效果差异。

## 测试

零第三方依赖，标准库 unittest：

```bash
python -m unittest discover -s tests
# Ran 47 tests ... OK
```

覆盖：抽取校验、401/500、模型不存在时自动切换、无 Key 本地调用、URL 归一化、
本地端点探测（真实起 HTTP 服务）、纠错链、完整流水线、幂等、dry-run、`valid_until`。

## 目录

```
kg_metabolism/
├── main.py                 CLI（demo/discover/run/status/cleanup/check）
├── kgm/
│   ├── config.py           路径、端点、Key（本地优先）
│   ├── llm.py              OpenAI 兼容客户端（显式失败 / 模型自动切换 / 重试）
│   ├── local.py            本地端点扫描与模型选择
│   ├── schema.py           抽取结果结构与校验
│   ├── extractor.py        提示词 + LLM/离线两种实现
│   ├── kernel.py           knowledge_graph 适配（入库、纠错、清理、墓碑）
│   ├── pipeline.py         一次完整运行
│   └── report.py           Markdown/JSON 报告
├── samples/                12 篇样例 + 离线抽取结果
├── tests/                  36 个 unittest
├── data/                   运行时：kb.json / audit.jsonl / tombstones.json
└── output/                 运行报告
```

## 限制

- 抽取质量取决于本地模型与提示词；样例只有 12 篇，**没有真实语料的人工标注评测**；
- 单进程、无调度；`cleanup` 由命令行或外部定时任务触发；
- 纠错匹配用文本相似度，同义改写召回有限，可换成向量检索；
- 提示词是中文的，英文内容需要改 `SYSTEM_PROMPT`。

## 许可

Apache License 2.0，见 [LICENSE](LICENSE)；分发时保留 [NOTICE](NOTICE)。
