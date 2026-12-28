# DSH 插件：Context Metabolism

把 Context Metabolism 的能力注册成 DSH 工具，模型可以在会话里直接调用。

| 工具 | 作用 |
| --- | --- |
| `context_score` | 给对话轮次打价值分（高价值 0.9 / 纠错 0.8 / 普通 0.5 / 闲聊 0.1） |
| `context_compact` | 把最老的连续低价值片段压成一句摘要，最近几轮不动 |
| `context_remember` | 持久化一条事实（名字、偏好、目标） |
| `context_recall` | 按关键词召回仍有效的事实（superseded 的不返回） |
| `context_correct` | 用新事实取代旧事实，旧事实停止被召回 |
| `context_sweep` | 清理过期项并返回各层活跃数量 |

存储是一个 JSON 文件（默认 `~/.dsh/storages/context-metabolism/context.json`），写入用临时文件 + rename，零第三方依赖。

## 一键安装（推荐）

**双击本目录的 `run.bat`** 即可（也可以在 PowerShell 里执行 `.\run.bat`）。
脚本会自动识别 DSH 的 `desktop` / `web` profile，调用 `install.ps1` 完成安装，
失败时会停住并显示错误信息。

也可以只运行 PowerShell 脚本：

```powershell
cd "D:\Context Metabolism\dsh-plugin"
.\install.ps1 -Profile desktop
```

脚本做两件事：

1. 把插件复制到 `<DSH_HOME>/profiles/<profile>/node_modules/dsh-plugin-context-metabolism`（`DSH_HOME` 默认 `~/.dsh`）；
2. 把 `dsh-plugin-context-metabolism` 注册进该 profile 的 `package.json` → `dsh.profile.bundles`（原文件备份 `package.json.bak-cm`）。

如果 `~/.dsh/cordis.patch.yml` 不存在也没关系——脚本不依赖它。

然后**完全退出并重启 DSH**，`context_score` 等工具会出现。

## 手动安装

```powershell
$profile = "$env:USERPROFILE\.dsh\profiles\desktop"
$dst = "$profile\node_modules\dsh-plugin-context-metabolism"
New-Item -ItemType Directory -Force "$dst\lib" | Out-Null
Copy-Item -Force .\lib\* "$dst\lib"
Copy-Item -Force .\package.json,.\cordis.patch.yml $dst
```

然后在 `$profile\package.json` 的 `dsh.profile.bundles` 数组里加入
`"dsh-plugin-context-metabolism"`，再重启 DSH。

## 配置

```yaml
- id: context-metabolism
  config:
    dataDir: 'D:/somewhere/context-data'   # 留空则用 ~/.dsh/storages/context-metabolism
```

## 测试

```powershell
node --test test/logic.test.mjs
```

纯逻辑（打分、压缩、存储、召回）不依赖 DSH，可单独测。

## 卸载

删除 profile 的 `node_modules/dsh-plugin-context-metabolism`，并删掉 `cordis.patch.yml` 里的 `context-metabolism` 行。

## 兼容性

插件只用 Node 内置模块，不 import 任何 `@deepseek-ai/*` 包，因此不触发 DSH 的运行时版本门禁。已在 DSH 0.2.1-rc.5 实测通过（启动日志：`module loaded → apply() called → registered 5 tools`）。


## 三级缓存

| 层 | 用途 | TTL | 续期 |
| --- | --- | --- | --- |
| **L1** 永久 | 姓名、目标、核心设定 | 永不过期 | — |
| **L2** 工作记忆 | 项目进度、近期方案 | 90 天 | 每次 recall 续期（LRU） |
| **L3** 瞬时 | 寒暄、天气、废话 | 7 天 | 不续期 |

`context_remember` 会按内容自动判层（姓名/目标 → L1，普通陈述 → L2，闲聊 → L3），
也可以用 `tier: "L1" | "L2" | "L3"` 强制指定。

`context_sweep` 手动清理过期项；`context_remember` / `context_recall` 和插件加载时也会顺手清理。
过期项标记为 `expired` 保留审计，但不再被召回。


## 召回

- 精确短语命中：0.95；
- 同义词扩展：论文 ↔ paper/文章，项目 ↔ 工程/project，专利 ↔ patent/知识产权，目标 ↔ goal/计划，模型 ↔ model/算法；
- 中文双字 n-gram 余弦 + **查询覆盖率**（短查询命中不会被长文本稀释）。

阈值 0.15。全部本地计算，不依赖 embedding 模型；后续可替换为真实向量服务。
