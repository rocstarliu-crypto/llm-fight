# GitHub 云端 AI：单模型咨询 + 双模型讨论

## 一句话

以后可以把 GitHub 的一个固定 Issue 当成“AI 输入窗口”：

- `/ask`：一个 Key / 一个模型，直接咨询问题；
- `/debate`：两个模型先独立回答，再进行第二轮匿名互评/反驳；
- 本地电脑不用配置 Python；
- GitHub Actions 自动安装依赖、调用 API、生成 Word/Markdown；
- 结果自动进入 `llm_panel_agent_team/output/run_<ID>/` 并回帖结果链接。

---

## 1. 两种模式

### 单模型咨询 ask

```text
你在入口 Issue 留言
        ↓
/ask provider:model
你的问题
        ↓
GitHub Action 自动启动
        ↓
一个模型回答
        ↓
answer.md + answer.docx
```

这相当于：不在 ChatGPT 问，而是在 GitHub 中提交问题，让云端 API 回答。

### 双模型讨论 debate

```text
同一个问题
   ↓
模型1独立回答 ─┐
模型2独立回答 ─┘
   ↓
第二轮匿名互评 / 反驳 / 修正
   ↓
panel.md + panel.docx
```

---

## 2. 支持的 Provider

| Provider | 默认 Secret | Base URL |
|---|---|---|
| TokenClub | `TOKENCLUB_API_KEY` | 默认 `https://api.tokenclub.hk/v1`，可修改 |
| OpenRouter | `OPENROUTER_API_KEY` | `https://openrouter.ai/api/v1` |
| OpenAI | `OPENAI_API_KEY` | 官方默认 |
| Anthropic | `ANTHROPIC_API_KEY` | 官方默认 |
| Google | `GOOGLE_API_KEY` | 官方默认 |

TokenClub 按 OpenAI-compatible 方式调用，即：

```text
OpenAI Python SDK
        +
TokenClub API Key
        +
自定义 Base URL
        +
TokenClub 控制台精确模型 ID
```

### TokenClub Base URL 可修改

程序默认尝试：

`https://api.tokenclub.hk/v1`

如果你在 TokenClub 控制台看到的 API Base URL 不同：

**Settings → Secrets and variables → Actions → Variables → New repository variable**

建立：

`TOKENCLUB_BASE_URL`

值填写 TokenClub 控制台给出的完整 Base URL。

此后不用修改 Python。

---

## 3. Key 只配置一次

进入：

**仓库 → Settings → Secrets and variables → Actions → Secrets**

### 一个 TokenClub Key

建立：

`TOKENCLUB_API_KEY`

之后 `ask` 可直接使用；`debate` 的两个 TokenClub 模型也可以共用这个 Key。

### 两个模型分别使用两个 Key

可另外建立：

- `PANEL_API_KEY_1`
- `PANEL_API_KEY_2`

优先级：

```text
PANEL_API_KEY_1 / PANEL_API_KEY_2
        ↓ 如果没配置
对应厂商的 TOKENCLUB_API_KEY / OPENROUTER_API_KEY / ...
```

所以同时支持：

- 1 个 Key → 1 个模型；
- 1 个 Key → 2 个模型；
- 2 个不同 Key → 2 个模型；
- 2 个不同厂商 → 2 个模型。

**真实 Key 不要写到 Issue、评论、README 或普通 workflow 输入框。**

---

## 4. 最简单的输入接口：固定 Issue

### 单模型咨询

在入口 Issue 下评论：

```text
/ask tokenclub:gpt-5.6-sol
请详细分析：
为什么……
```

格式只有两部分：

```text
第一行：/ask 厂商:模型ID
第二行开始：你的完整问题
```

### 双模型讨论

```text
/debate tokenclub:gpt-5.6-sol tokenclub:claude-sonnet-4-6
请围绕以下主题进行两轮讨论：
……
```

也可跨接口：

```text
/debate tokenclub:gpt-5.6-sol openrouter:anthropic/claude-sonnet-4.5
……
```

---

## 5. 提交评论后发生什么

只要评论第一行以 `/ask` 或 `/debate` 开头：

1. GitHub 自动触发 `LLM Panel - GitHub Issue Chat`；
2. 自动建立 Ubuntu 云端运行环境；
3. 自动安装 Python 和全部依赖；
4. 从 GitHub Secrets 读取 Key；
5. 执行 ask 或 debate；
6. 自动生成 Word / Markdown；
7. 自动提交到 output 文件夹；
8. 同时保存 Actions Artifact；
9. Issue 自动回复 Run ID 和结果链接。

### ask 输出

```text
llm_panel_agent_team/output/run_<ID>/
├─ answer.md
├─ answer.docx
└─ RUN_SUMMARY.txt
```

### debate 输出

```text
llm_panel_agent_team/output/run_<ID>/
├─ panel.md
├─ panel.docx
└─ RUN_SUMMARY.txt
```

---

## 6. 传统 Actions 表单仍保留

路径：

**Actions → LLM Panel - Cloud Ask or Debate → Run workflow**

可手动选择：

- mode：ask / debate
- topic
- provider_1 / model_1
- provider_2 / model_2
- output_format

所以有两个入口：

```text
入口A：固定 Issue 评论     ← 最方便，推荐日常使用
入口B：Actions Run workflow ← 配置更直观，适合测试
```

---

## 7. TokenClub 常见错误

### 401 / Unauthorized

检查 Key 是否正确、是否失效、账户是否有可用额度。

### model not found

`model` 必须填 TokenClub 控制台显示的精确模型 ID。

### endpoint / 404

检查 `TOKENCLUB_BASE_URL`。

默认值：

`https://api.tokenclub.hk/v1`

如果 TokenClub 控制台提供了其他地址，以控制台为准。

---

## 8. 安全

Issue 工作流只响应仓库 Owner / Member / Collaborator 发出的 `/ask` 与 `/debate`，防止陌生人消耗你的 API 余额。

如果仓库是公开仓库，那么：

- 你写在 Issue 里的问题是公开的；
- 自动提交到 `output/` 的结果也是公开的。

涉及环评项目、企业资料、合同、客户信息等保密内容时，应使用私有仓库，或后续启用“只保存 Artifact、不写回仓库”的保密模式。

---

## 9. 推荐日常用法

### 普通咨询

```text
/ask tokenclub:你的模型ID
【你的问题】
```

### 重要问题交叉验证

```text
/debate tokenclub:模型A tokenclub:模型B
【你的问题】
```

把模型 ID 换成 TokenClub 控制台当前实际提供的模型即可。
