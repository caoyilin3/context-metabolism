# Context Metabolism

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24718399.svg)](https://doi.org/10.5281/zenodo.24718399)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24589343.svg)](https://doi.org/10.5281/zenodo.24589343)

> 给 AI 的上下文装上「新陈代谢」：该记的记住，该忘的忘掉，说错了能纠正，淘汰了还能召回。

Context Metabolism 是一个与模型解耦的上下文中间件。它不把对话历史一股脑塞给模型，而是按生命周期管理：

- **高价值**（名字、偏好、目标）写进 `knowledge_graph`，长期保留；
- **低价值**（寒暄、天气、过期报错）在窗口将满时压缩成一句；
- **说错了**：旧说法立即标记 `superseded` 并从上下文剔除，知识库里同步 `deprecated`；
- **被淘汰**的事实需要时从知识库动态召回，只返回 `active` 且未过期的条目。

> English: a model-agnostic middleware that scores, compresses, supersedes and recalls AI context, backed by a knowledge graph with lifecycle and correction chains.

三个与模型解耦、可直接嵌入 [`kg_metabolism`] 的插件，以及配套的评测/压测/演示工具。

| 插件 | 文件 | 解决什么问题 |
| --- | --- | --- |
| 规则分类 | `kgm/rules.py` | 1.5B 模型判四类不可靠；用关键词先把 correction / misinformation 定性，模型只抽三元组 |
| 运行锁 | `kgm/lock.py` | 定时任务重叠时两个进程同写一个 JSON 库；跨进程文件锁，抢不到直接跳过 |
| 上下文记忆 | `kgm/context.py` | 对话价值打分、低价值压缩、纠错替换、淘汰后从 knowledge_graph 动态召回 |

## 目录

```
Context Metabolism/
├── drop-in/                # 直接复制到宿主项目根目录
│   ├── kgm/rules.py
│   ├── kgm/lock.py
│   ├── kgm/context.py
│   └── tools/              # eval_run / stress_lock / compat_check / mock_llm / context_demo
├── tests/                  # 插件测试（依赖宿主，默认 KGM_HOST=D:\kg_metabolism）
├── samples/                # 闭环、混合、评测三套数据 + 离线 fixtures
├── docs/
│   ├── INTEGRATION.md      # 核心文件需要的 4 处改动（可直接复制）
│   └── METRICS.md          # 1.5B 实测指标、兼容性、并发压测结果
├── apply.ps1 / apply.sh    # 复制到宿主并跑测试
├── LICENSE                 # Apache-2.0
└── NOTICE
```

## 安装

```powershell
# 复制到宿主（默认 D:\kg_metabolism）
.\apply.ps1 -Host "D:\kg_metabolism"

# 或者手动
Copy-Item -Recurse -Force .\drop-in\* D:\kg_metabolism
```

然后按 `docs/INTEGRATION.md` 在核心文件里加 4 处接线（每处都有现成代码块）。

## 测试

测试依赖宿主项目的 `kgm` 包，用环境变量指定：

```powershell
$env:KGM_HOST = "D:\kg_metabolism"       # 宿主
$env:KG_PATH  = "D:\knowledge_graph_clean"  # 生命周期内核
python -m unittest discover -s tests -v
```

只测规则/锁（不依赖内核）：

```powershell
python -m unittest tests.test_rules tests.test_lock -v
```

## DSH 插件

`dsh-plugin/` 把同一组能力接进 DeepSeek Harness：模型可以直接调用 `context_score` /
`context_compact` / `context_remember` / `context_recall` / `context_correct` / `context_sweep` 六个工具。

**双击 `dsh-plugin\run.bat`** 即可一键安装（根目录的 `run.bat` 也行）。
也可以手动执行 `.\install.ps1 -Profile desktop`。

安装后重启 DSH 即可。细节见 [dsh-plugin/README.md](dsh-plugin/README.md)。

## 指标一览

> 完整数据与口径见 [docs/METRICS.md](docs/METRICS.md)。只有 1.5B 是实测；7B / 云端标“未实测”。

| 指标 | 本地 1.5B（实测） | 本地 7B | 云端 API |
| --- | --- | --- | --- |
| 单元测试 | 66 个 / 1.72s | 同代码 | 同代码 |
| 评测集耗时 | 12.47s / 7 篇 | 待测 | 待测 |
| 格式崩溃 | 0 / 7 | 待测 | 待测 |
| 纠错链命中率 | 66.7%（2/3） | 待测 | 待测 |
| 分类准确率 | 规则接管，与模型无关 | 同左 | 同左 |
| 摘要质量 | 跑偏，回退规则 | 待测 | 待测 |
| 并发锁 | 8 进程压测通过 | 同代码 | 同代码 |
| 协议兼容 | prefill / strict / cloud 三模式一致 | 同代码 | 已用 mock 验证 |

补齐 7B / 云端的数字：只改 `.env` 的 `LLM_BASE_URL`，再跑 `python tools/eval_run.py`，对比三份 `eval_report.json`。

## 设计约束

- **与模型解耦**：三个插件都不调用模型；只有 `context.compact()` 可选调用，失败自动回退。
- **与内核解耦**：只依赖 `knowledge_graph` 的公开 API（`Engine.add/update/search`），不碰存储实现。
- **零第三方依赖**：只用标准库。
- **显式失败**：锁冲突抛 `RunLockedError`，分类不命中返回 `None`，不静默兜底。

## 许可

Apache License 2.0，见 [LICENSE](LICENSE)；分发时保留 [NOTICE](NOTICE)。
