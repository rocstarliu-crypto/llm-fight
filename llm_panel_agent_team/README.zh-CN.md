🌐 **语言 / Language：** [简体中文](README.zh-CN.md) | [English](README.md)

# ⚖️ LLM Panel Agent Team｜多模型独立评审与匿名辩论

> **一句话说明：** 把同一个问题或同一份文本同时交给多个大模型，让它们先独立回答，再选择性进入第二轮匿名互评/反驳，最后把分歧、Token 和费用汇总成一份 `panel.md` 报告。

## 先说清楚：这到底是什么？

它不是一个现成网页，也不是 ChatGPT 那样的聊天窗口，更不是 GitHub 自带的功能。

当前版本本质上是一个 **Python 命令行程序**：

```text
你输入问题 / 文件
        ↓
Python 脚本 llm_panel_agent_team.py
        ↓
OpenRouter（只需要 1 个 API Key）
        ↓
OpenAI / Anthropic / Google 等多个模型并行回答
        ↓
可选：第二轮匿名互评、反驳
        ↓
终端实时显示 + 保存完整 panel.md
```

可以把它理解成一个“**多模型评审会**”：

- 第一轮：每个模型独立作答，互相看不到答案，减少“后面的模型被前面的答案带偏”。
- 第二轮（可选 `--rebut`）：模型看到其他模型的匿名答案，并对具体观点进行支持、反驳、承认错误或补充遗漏。
- 最后：程序按“具体争议点”重新归组，并标记 `CONTESTED`（存在明显分歧）的项目。

它**不是简单投票器**。最终结论仍需要人判断。

---

## 你截图里的页面是什么？

你在 GitHub 里看到的那一大页，是这个目录里的 **README.md 使用说明，被 GitHub 自动渲染成网页**。

它的作用是“说明书”，不是程序的输入界面。

| 你看到的内容 | 实际是什么 | 在哪里使用 |
|---|---|---|
| GitHub 上的 README 页面 | 项目说明书 | 浏览器/GitHub 查看 |
| `git clone ...` | 下载代码的命令 | PC 的 PowerShell / CMD / Terminal |
| `pip install ...` | 安装 Python 依赖 | PC 终端 |
| `OPENROUTER_API_KEY` | OpenRouter API Key | 设置为电脑环境变量 |
| `python llm_panel_agent_team.py ...` | 真正运行程序 | PC 终端 |
| `panel.md` | 最终完整结果文件 | 当前程序目录 |

**所以：GitHub 负责存放代码和说明；真正运行通常发生在你的 PC 终端里。**

---

## 当前支持哪些“输入界面”？

| 使用方式 | 当前是否原生支持 | 说明 |
|---|---:|---|
| Windows PowerShell / CMD | ✅ | 最直接、最适合当前版本 |
| macOS / Linux Terminal | ✅ | 直接运行 Python |
| VS Code / PyCharm 终端 | ✅ | 本质仍然是命令行 |
| GitHub 网页 | ❌ | GitHub 只展示和存放代码，当前没有网页表单 |
| ChatGPT 式聊天网页 | ❌ | 当前没有单独的聊天 UI |
| Codex / 其他代码智能体 | ⚠️ 可调用 | 只要它能运行该仓库、设置环境变量并执行 Python，本质仍是在调用这个脚本 |
| Word | ❌ | 当前不会直接生成 Word |
| GitHub Actions | ⚠️ 可扩展 | 当前目录没有专门的 Actions 工作流，需另行配置 |

---

## 输入是什么？输出是什么？

### 输入方式 1：直接问一个问题

```powershell
python llm_panel_agent_team.py --question "这里写你的问题"
```

例如：

```powershell
python llm_panel_agent_team.py --question "数据库并发预订场景中，乐观锁和队列分别适合什么情况？"
```

### 输入方式 2：让模型共同审查一个文本文件

```powershell
python llm_panel_agent_team.py --file sample_diff.patch
```

`--file` 可以用于代码 diff、设计说明、技术文档等文本材料。

### 输入方式 3：开启第二轮匿名反驳

```powershell
python llm_panel_agent_team.py --question "你的问题" --rebut
```

或者：

```powershell
python llm_panel_agent_team.py --file sample_diff.patch --rebut
```

### 输出在哪里？

程序有 **两份输出**：

1. **终端实时输出**  
   每个模型回答完成后，会直接显示在 PowerShell / CMD 窗口里。

2. **完整 Markdown 报告**  
   默认保存为：

```text
panel.md
```

就在你运行脚本的当前文件夹里。

它不是 Word，也不是网页聊天记录，而是一份普通 Markdown 文档。你可以用 VS Code、Typora、Obsidian 等打开；也可以把它提交到 GitHub 后直接在网页中查看。

如需修改输出文件名：

```powershell
python llm_panel_agent_team.py --question "你的问题" --rebut --out 我的评审结果.md
```

---

# Windows 小白版：从零开始运行

下面以 **Windows 10 / Windows 11 + PowerShell** 为主。

## 第 1 步：确认安装 Python

建议 Python 3.10 或更高版本。

打开 PowerShell，输入：

```powershell
python --version
```

如果能看到类似：

```text
Python 3.12.7
```

说明已经安装。

如果提示找不到 `python`，需要先安装 Python，并在安装时勾选 **Add Python to PATH**。

---

## 第 2 步：把仓库下载到电脑

如果已经安装 Git：

```powershell
git clone https://github.com/rocstarliu-crypto/llm-fight.git
cd llm-fight\llm_panel_agent_team
```

如果不使用 Git，也可以在 GitHub 仓库页面选择 **Code → Download ZIP**，解压后进入：

```text
llm-fight\llm_panel_agent_team
```

然后在该文件夹空白位置打开 PowerShell。

---

## 第 3 步：安装程序依赖

执行：

```powershell
python -m pip install -r requirements.txt
```

当前依赖很少，核心是 OpenAI Python SDK；程序通过它连接 OpenRouter。

---

## 第 4 步：申请 OpenRouter API Key

程序当前通过 OpenRouter 调用多个厂商模型，所以只需要 **一个 OpenRouter API Key**。

OpenRouter Key 页面：

https://openrouter.ai/keys

得到的 Key 通常类似：

```text
sk-or-xxxxxxxxxxxxxxxx
```

### 重要

**仅仅“填入/设置 API Key”不会消耗 Token。**

真正产生 Token 和费用的是：你运行脚本后，程序实际向模型发送请求并收到回答。

---

## 第 5 步：把 API Key 设置到 Windows

### PowerShell：只对当前窗口有效

```powershell
$env:OPENROUTER_API_KEY="sk-or-你的真实Key"
```

然后在同一个 PowerShell 窗口继续运行程序。

### CMD：只对当前窗口有效

```cmd
set OPENROUTER_API_KEY=sk-or-你的真实Key
```

### Windows：长期保存

```cmd
setx OPENROUTER_API_KEY "sk-or-你的真实Key"
```

设置后需要 **关闭并重新打开终端** 才会生效。

> 不要把真实 API Key 写进 README、Python 文件或上传到 GitHub。

---

## 第 6 步：先跑最简单的一次

```powershell
python llm_panel_agent_team.py --question "1+1为什么等于2？"
```

你会看到：

```text
round 1: asking 3 models in parallel

## 模型A
回答...

## 模型B
回答...

## 模型C
回答...

| model | status | time | tokens in/out | cost |
...
full panel written to panel.md
```

这时当前文件夹会新增：

```text
panel.md
```

---

## 第 7 步：开启“辩论/互评”模式

```powershell
python llm_panel_agent_team.py --question "你的主题" --rebut
```

第二轮中，每个模型会看到其他模型的匿名答案，并用以下标签表达立场：

| 标签 | 含义 |
|---|---|
| `UPHOLD` | 坚持自己的判断，并说明依据 |
| `REJECT` | 认为对方观点错误或夸大 |
| `CONCEDE` | 承认自己原来的判断有误 |
| `MISSED` | 承认对方发现了自己遗漏的问题 |

如果同一问题同时出现明显支持和反对，程序会标记：

```text
CONTESTED
```

这类争议点通常最值得人工重点检查。

---

# 它是不是“大模型辩论赛”？

**可以这样理解，但更准确的说法是：独立评审 + 匿名交叉质询。**

当前程序不是多个模型无限轮对话，也不是主持人持续组织自由辩论。

它当前只有：

```text
第 1 轮：独立作答
        ↓
第 2 轮：匿名查看别人答案并反驳/支持（可选）
        ↓
程序归组分歧
        ↓
人工最终判断
```

所以它特别适合：

- 代码审查
- 技术方案评审
- 设计方案找漏洞
- 同一问题多模型交叉验证
- 查找单一模型容易漏掉的问题
- 对一个主题收集不同推理方向

但不应该把“多数模型说一样”直接当成真理。

---

# Token 和费用是怎么消耗的？

程序默认通过 OpenRouter 调用三个模型：

```text
~openai/gpt-mini-latest
~anthropic/claude-haiku-latest
~google/gemini-flash-latest
```

一次运行的费用主要取决于：

- 你的输入有多长；
- 使用几个模型；
- 每个模型输出多长；
- 是否开启 `--rebut`；
- 所选模型的单价。

### 第一轮

同一份输入分别发送给每个模型。

如果使用 3 个模型，近似理解为：

```text
你的输入 × 3 份
+ 3 个模型各自的输出
```

### 第二轮 `--rebut`

第二轮通常明显更贵，因为每个模型除了重新看到原问题，还要看到：

- 自己第一轮的回答；
- 其他模型第一轮的回答；
- 反驳规则。

所以第二轮的输入 Token 会显著增加。

程序会在最后给出每个模型和总计的：

- 输入 Token；
- 输出 Token；
- 用时；
- OpenRouter 返回的费用。

---

# 更换模型

可以通过 `--models` 自己指定模型：

```powershell
python llm_panel_agent_team.py --question "你的问题" --models "openai/gpt-5.4,anthropic/claude-sonnet-5,google/gemini-3.8-flash"
```

模型 ID 以 OpenRouter 当前模型目录为准：

https://openrouter.ai/models

当前默认值采用 OpenRouter 的滚动别名，是为了减少固定模型 ID 被下线后程序直接失效的问题。

如果你为了复现实验结果，需要固定模型版本，可以手工在 `--models` 中指定固定 ID。

---

# 常用参数

| 参数 | 作用 | 示例 |
|---|---|---|
| `--question` | 直接输入一个问题 | `--question "你的问题"` |
| `--file` | 读取一个本地文本文件 | `--file sample_diff.patch` |
| `--rebut` | 开启第二轮匿名互评 | `--rebut` |
| `--models` | 指定模型列表 | `--models "模型1,模型2,模型3"` |
| `--timeout` | 单个模型每轮最长等待秒数 | `--timeout 300` |
| `--out` | 修改结果文件名 | `--out result.md` |

`--question` 和 `--file` 二选一，不能同时使用。

---

# 最终的 panel.md 里面有什么？

完整报告大致按以下顺序：

```text
# Panel

1. 各模型 Token / 费用 / 耗时统计
2. 第二轮观点归组（如果开启 --rebut）
3. 你的原始问题
4. 模型 A 第一轮完整回答
5. 模型 A 第二轮完整回答
6. 模型 B 第一轮完整回答
7. 模型 B 第二轮完整回答
8. 模型 C ...
```

也就是说，它不会只给你一句“最终结论”，而是保留完整讨论过程，方便人工复核。

---

# 一个实际例子

假设你想比较两个技术方案：

```powershell
python llm_panel_agent_team.py --question "方案A和方案B分别有什么风险？请重点找容易被忽略的问题。" --rebut
```

程序会：

```text
A模型独立分析 ─┐
B模型独立分析 ─┼─→ 第一轮结果
C模型独立分析 ─┘
                ↓
        互相匿名查看其他结果
                ↓
      支持 / 反驳 / 承认 / 补漏
                ↓
        分歧点标记 CONTESTED
                ↓
             panel.md
```

这就是它最核心的价值：**不是让一个模型“想得更久”，而是让多个彼此独立的模型先分别判断，再互相挑战。**

---

# 常见问题

### 1. GitHub 页面能直接输入问题吗？

不能。当前 GitHub 页面只是 README 和源代码。

### 2. 能像 ChatGPT 一样输入一句话，然后下面出现多个模型聊天吗？

当前没有这种图形界面。现在要在终端里用 `--question` 输入。

### 3. 能不能在 Codex 里运行？

只要 Codex 的运行环境能访问这个仓库、安装依赖、设置 `OPENROUTER_API_KEY` 并执行 Python，就可以调用。

但它仍然是在运行 `llm_panel_agent_team.py`，不是 Codex 自带的“多模型辩论功能”。

### 4. 设置 API Key 就开始扣费吗？

不会。只有真正发出模型请求时才产生 Token 和费用。

### 5. 它最后会生成 Word 吗？

当前不会。默认生成 `panel.md`。

### 6. 能不能只跑第一轮，不辩论？

可以。不加 `--rebut` 即可。

### 7. 一个模型失败会不会导致全部失败？

不会。代码会记录该模型的 `error`，其他模型继续完成。

### 8. 为什么使用 OpenRouter？

因为一个 OpenRouter Key 可以统一调用多个厂商模型，避免分别管理 OpenAI、Anthropic、Google 等多个 API Key。

---

# 使用建议

第一次使用建议只做三件事：

```text
① 先用一个很短的问题跑通
② 确认 panel.md 正常生成
③ 再加 --rebut 看第二轮
```

先不要一开始就上传很长的文件或使用昂贵模型，这样最容易判断配置是否正确，也更容易控制费用。

---

## 原项目设计思想

单个评审模型会有单一盲区；如果把多个模型放进同一个连续聊天里，后面的模型又可能受到前面答案的锚定。

本工具第一轮刻意让所有模型 **同时收到完全相同的提示词，并且互相看不到答案**。

第二轮才把其他回答匿名展示给它们，让错误发现必须经受其他模型的质疑。

最终人工仍然需要回到原始材料核实。

---

## Requirements

- Python 3.10+
- OpenRouter API Key
- Python 依赖见 `requirements.txt`

## License

许可证见同目录 `LICENSE`。


---

# 新增：会议式讨论、执笔与最终收敛

除现有“独立回答 + 匿名互评”模式外，重要议题建议按完整会议流程运行：

```text
主持人先拆成至少3个核心问题
→ 各 Agent 独立盲答
→ 主持人根据项目和实际回答提炼冲突/遗漏
→ 每个 Agent 对其他人的回答发表意见
→ 回应与修正
→ 形成阶段共识
→ 全员推荐执笔人
→ 执笔人写最终稿 V1
→ 全员复核优化
→ 执笔人修订
→ 主持人控制争议并验收
→ 最终收敛稿交老板
```

### 主持人做什么
主持人首先把老板给出的主题拆成**至少 3 个核心问题**，问题要清晰、封闭、可验收；复杂项目可以继续增加，不能只给一个过大的泛问题。第一轮独立回答结束后，主持人要根据**项目实际情况和各 Agent 的真实回答**，找出冲突、遗漏、互补点和关键假设，再要求每个 Agent 对其他 Agent 的回答明确发表意见：同意什么、反对什么、遗漏什么、哪里可优化，并说明理由。主持人同时负责限制字数和回答格式、控制跑题与重复争论，并决定何时进入下一阶段。主持人原则上不兼任执笔人。对同一争议点，若 2 轮后没有新增证据或新理由，应停止重复争论；纯措辞问题由主持人按“准确、清晰、简洁、完整”裁定，实质分歧无法统一时保留给老板。

### 执笔人 / 记录员做什么
讨论基本完成后，由所有 Agent 按“结构、准确、完整、简洁、可用”五项推荐执笔人，可以投自己，也可以投别人，主持人综合投票和表现指定。执笔人只负责把已经形成的共识写成高质量最终稿，没有额外裁决权。

执笔后必须把最终稿再次发给所有 Agent。其他 Agent 不是只能“补充”，而是可以提出 **删除、改写、重组、合并、补充、证据修正**。有依据的优化应吸收；不接受时要说明理由。直到全员没有新的实质异议，再由主持人宣布收敛。

### 默认表达纪律
每轮都应先结论后理由，只回答本轮问题，语言凝练，禁止瀑布式长答和重复观点。批评必须指出具体问题及理由；被批评者要明确“接受并修正”或“坚持并给依据”。

完整规则见：[`讨论收敛规则.md`](讨论收敛规则.md)。
