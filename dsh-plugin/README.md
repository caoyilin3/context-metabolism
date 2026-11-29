# DSH 插件：Context Metabolism

把 Context Metabolism 的五个能力注册成 DSH 工具，模型可以在会话里直接调用。

| 工具 | 作用 |
| --- | --- |
| `context_score` | 给对话轮次打价值分（高价值 0.9 / 纠错 0.8 / 普通 0.5 / 闲聊 0.1） |
| `context_compact` | 把最老的连续低价值片段压成一句摘要，最近几轮不动 |
| `context_remember` | 持久化一条事实（名字、偏好、目标） |
| `context_recall` | 按关键词召回仍有效的事实（superseded 的不返回） |
| `context_correct` | 用新事实取代旧事实，旧事实停止被召回 |

存储是一个 JSON 文件（默认 `~/.dsh/storages/context-metabolism/context.json`），写入用临时文件 + rename，零第三方依赖。

## 安装

```powershell
cd "D:\Context Metabolism\dsh-plugin"
.\install.ps1 -Profile desktop
```

脚本做三件事：

1. 把插件复制到 `~/.dsh/profiles/<profile>/node_modules/dsh-plugin-context-metabolism`；
2. 在 `~/.dsh/cordis.patch.yml` 追加一行 `insert`（自动备份）；
3. 用 `dsh --profile <profile> --dump-config` 验证插件行已进入组合树。

然后**重启 DSH**，`context_score` 等工具会出现。

## 手动安装

```powershell
$dst = "$env:USERPROFILE\.dsh\profiles\desktop\node_modules\dsh-plugin-context-metabolism"
New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item -Recurse -Force .\lib,.\package.json,.\cordis.patch.yml $dst
```

在 `~/.dsh/cordis.patch.yml` 末尾追加：

```yaml
- insert:
    - id: context-metabolism
      name: dsh-plugin-context-metabolism
      config:
        dataDir: ''
```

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
