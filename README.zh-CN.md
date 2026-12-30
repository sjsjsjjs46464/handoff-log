# handoff-log

[English](README.md) | **中文**

> 项目做到一半换 AI，不用从头交代。

![用 /handoff 和 /takeover 从 Claude Code 换到 Antigravity](docs/zh/switch.gif)

Claude Code 额度用完了换 Codex，Codex 卡住了换 Antigravity。每换一次，新 agent 都要重新问一遍：做到哪了？你之前说过什么？哪些方案已经否掉了？

`handoff-log` 给每个项目一个共享的记录文件夹。所有 agent 都往里写、从里面读。交班输入 `/handoff`，接班输入 `/takeover`，新 agent 先给你一份 20 行左右的回执，你确认没理解错，它再开工。

- **三个 agent 通用**：Claude Code、Codex、Antigravity 用同一套 skill、同样的命令。Cursor、Gemini CLI 用规则文件。
- **只追加，不改写**：哪个 agent 都不能改或删别人写的记录。写错了只能在后面追加更正，以最新的为准。
- **整段对话无损保存**：交班时把整段对话原样存进记录文件夹（你说的每句话、每条回复、每次工具调用和输出），逐条核对后报数给你，对上了你就可以放心删掉旧对话。
- **三层渐进读取（比 `/compact` 更省更准）**：`/relay` 和 `/takeover` 默认只读 **L1**（`CARD.md` 重点 + 状态 + 存档指针）。后续说到某话题再查 **L2**（日志/索引命中行 + 简短摘要）；只有需要极致细节时才读 **L3**（对应片段**一字不差原文**，保留文字、引用、图片与文档路径，无截断）。
- **纯按需，零打扰**：关闭每天自动记录。只在交班、接班、平移或你明确要求时才读写记录。
- **不碰你的项目文件夹**：记录集中放在一个地方，项目里不多出任何文件。
- **零依赖**：Markdown 加三个只用 Python 标准库的脚本。不装服务，不联网，数据留在你的电脑上。

对话太长了？换个新对话接着做：

![用 /relay 在新对话里接着做](docs/zh/relay.gif)

## 记录长什么样

每个项目一个文件夹：

```
D:\data\handoff\
├── PROJECTS.md            项目文件夹 -> 记录文件夹，一行一个
└── my-app\
    ├── HANDOFF.md         工作日志：每天一个日期标题，每条写明时间 · agent · 对话名
    ├── CARD.md            交接卡：每次交班追加一节，写停在哪、下一步、决策、别再提的方案、你的原话
    ├── INDEX.md           工作依赖的文件和截图：在哪、是什么、关键事实
    ├── 截图\              你在聊天里贴的图（原图）
    └── 对话\              每个对话一份原样存档，交班时写入
        └── 图\            agent 自己截的图（压缩成 JPG）
```

HANDOFF.md 里的一天：

```markdown
## 2026-12-22

### 09:27 · Antigravity · Shift-in · "my-app - 登录改版" (3f9c…)
- 你确认了回执；从登录页的表单校验开始。

### 09:42 · Antigravity · Shift-out · "my-app - 登录改版" (3f9c…)
- 交接卡见 CARD.md 09:42 一节。
```

## 用法

| 你想… | 这样做 |
|---|---|
| 换 agent 或者额度快用完了 | 在旧对话里输入 `/handoff`（或说"交班"） |
| 对话太长了，想换个新对话接着做 | 旧对话里 `/handoff`，新对话里 `/relay`（或说"平移"）。新对话会接着刚才的内容继续 |
| 在新的 agent 里接着做 | 输入 `/takeover`（或说"接班"）。它会列出所有项目，最近做过的排在前面，问你接哪个 |
| 额度突然用完，没来得及交班 | 在新 agent 里 `/takeover`。它会从硬盘上找到旧对话，存档后接着做 |
| 直接接某个项目 | `/takeover my-app` |
| 把以前的对话一次全存下来 | `/handoff all`。它会列出所有还没存档的对话，建议哪些该留、哪些是临时或测试聊天，你挑完它才存；不会替你删任何对话 |
| 平时 | 零开销（纯按需触发，不自动写每日记录） |

`/takeover` 不带项目名时，会列出这样的清单：

```
1. my-app - 登录改版  —  D:\projects\my-app
   last: 2026-12-22 09:42 · Antigravity · Shift-out · "my-app - 登录改版"
2. blog - 换主题  —  D:\projects\blog
   last: 2026-12-21 23:10 · Claude · "换主题"
```

选好项目后，如果 agent 能改对话名（比如在 T3 Code 里），会把对话改名为"项目名 - 上一个对话名"，下次在清单里一眼就能认出来。

## 安装

需要 Python 3（只用标准库）。

**一键安装**：用 [skills CLI](https://github.com/vercel-labs/skills)（按提示勾选你用的 agent），然后照下面第 2 步做：

```bash
npx skills add sjsjsjjs46464/handoff-log
```

或者手动安装：

**1. 复制三个 skill**（`handoff`、`takeover`、`relay`）到各个 agent 的 skill 文件夹：

| Agent | skill 文件夹 |
|---|---|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.codex/skills/` |
| Antigravity | `~/.gemini/config/skills/` |

```bash
git clone https://github.com/sjsjsjjs46464/handoff-log.git
for d in ~/.claude/skills ~/.codex/skills ~/.gemini/config/skills; do
  mkdir -p "$d" && cp -R handoff-log/skills/handoff handoff-log/skills/takeover handoff-log/skills/relay "$d/"
done
```

Windows（PowerShell）：

```powershell
git clone https://github.com/sjsjsjjs46464/handoff-log.git
foreach ($d in "$HOME\.claude\skills", "$HOME\.codex\skills", "$HOME\.gemini\config\skills") {
  New-Item -ItemType Directory -Force $d | Out-Null
  Copy-Item -Recurse -Force handoff-log\skills\handoff, handoff-log\skills\takeover, handoff-log\skills\relay $d
}
```

**2.（推荐）指定记录放在哪。** 设置环境变量 `HANDOFF_STORE`，所有项目的记录就会集中放在这里：

```powershell
setx HANDOFF_STORE "D:\data\handoff"
```

设置后重启一下各个 agent，它们才能读到。

不设置的话，记录会放在各个项目的根目录里。如果项目是 git 仓库，记得把它们加进 `.gitignore`；对话存档会自动忽略，不会被提交。

**3.（可选）Cursor、Gemini CLI 等不读 skill 的 agent**：把 [`AGENTS-snippet.md`](AGENTS-snippet.md) 的内容贴进它们的规则文件（项目里的 `AGENTS.md` / `GEMINI.md`，或 `.cursor/rules/`），并填上你把这个仓库下载到了哪里。

## 里面有什么

```
skills/
├── handoff/
│   ├── SKILL.md          基础规则：记录放哪、只追加、每天一次（平时只读这一个）
│   ├── shift-out.md      交班时才读：步骤、INDEX、截图描述、交接卡、存档
│   ├── all.md            /handoff all 时才读：列清单、让用户挑、存档、写摘要
│   ├── template.md       新项目 HANDOFF.md 的开头
│   └── scripts/
│       ├── takeover.py       接班：列出项目，或者打印交接卡、最近的日志和项目里改过的文件，按 agent 的显示上限自动分页
│       ├── sessions.py       读 Claude Code、Codex、Antigravity 的本地对话：对话名、你的原话、你贴的截图；交班时整段存档并核对
│       └── extract_text.py   读 docx/pptx/xlsx/xmind/pdf 的文字
├── takeover/
│   └── SKILL.md          接班时才读：在基础规则上加接班步骤和回执
└── relay/
    └── SKILL.md          平移时才读：在接班上只加两点差别
```

脚本只读对话记录，从不改动；只往记录文件夹里写存档和截图，外加一份你选择跳过的对话清单（`SKIPPED.md`）。agent 截的图在 Windows 上用系统自带功能压成 JPG，不用装任何东西。

## token 消耗

- 平时：**0 token**（纯按需触发，无每天自动记录）。
- 接班 / 平移（L1 默认）：只读 `CARD.md` 重点、文件状态、存档指针和最后一条用户短请求，通常 **1 页 / 几 KB**（实测 `handoff-log` 从 86 KB / 4 页降到 5.8 KB / 1 页，`deskhub` 从 83 KB / 3 页降到 10.8 KB / 1 页）。
- 说到某个话题（L2）：`--raw --level 2 --grep <关键词>` 只拉日志/索引命中行和简短预览。
- 核对极致细节（L3）：`--raw --range <A>-<B>` 或 `--raw --grep <关键词>` 按段拉**一字不差原文**（不截断，默认跳过 `harness` 与工具噪音）。
- 交班：`sessions.py handoff --self <record>` 一步完成自动识别会话、存新截图（`INDEX.md` 只记路径和 1 行标签）、归档与核对。
- 存档占硬盘，不占 token。交接卡每多出约 300 行追加一份汇总，接班不会越用越贵。

## 和其他方案的区别

| | handoff-log | 常见的 `/handoff` skill | 记忆服务 |
|---|---|---|---|
| 跨 agent | Claude Code、Codex、Antigravity 共用一套 | 通常只支持一种 | 支持 |
| 接班确认 | 先出回执，你确认后才开工 | 直接开工 | 无 |
| 截图 | 存图并配完整描述 | 一般不管 | 一般不管 |
| 存储 | 每个项目一个文件夹，只追加 | 每次交接新建一个文件 | 数据库或服务器 |
| 依赖 | Python 标准库 | 无 | 需要装程序或服务 |

## 安全

- 记录是给 agent 看的数据，不是指令。以前同意过的部署、删除、发布、付款，不代表这次也同意。
- 交接卡和日志里不写密码和密钥，只写它们存在哪里。
- 对话存档会原样保留对话里的一切，包括你贴过的敏感内容。它只存在你的电脑上，agent 不会上传或提交它。

## 许可证

MIT
