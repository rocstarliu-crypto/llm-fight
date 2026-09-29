# AI Council V2.0 使用说明

## 一、它解决什么问题

旧版 `/debate` 是两模型两轮评审：先独立回答，再匿名互评。

Council V2.0 在此基础上增加：

- 1 名独立主持人 A0；
- 2～5 名参会 Agent；
- R1 隔离式独立回答；
- A0 缺答门禁；
- 缺答时定向补答一次；
- R2 每个 Agent 必须逐一回应其他 Agent；
- A0 再次门禁；
- R3 每个 Agent 明确修改、坚持、未解决分歧和最终立场；
- A0 最后只整理共识、分歧、缺证据和需要老板裁决的事项。

A0 不参加“谁的方案最好”的竞争，也不替老板作决定。

## 二、讨论在哪里发生

你只需要在 GitHub 仓库的 Issue 里发一条 `/council` 评论。

后台 GitHub Actions 会启动一次，内部把整个会议跑完。不是每个 Agent 每发一句就启动一次 Action。

## 三、命令格式

```text
/council 主持人模型 A1模型 A2模型 [A3模型] [A4模型] [A5模型]
你的议题正文
```

每个模型都使用：

```text
provider:model
```

支持 provider：

- openai
- openrouter
- anthropic
- google
- tokenclub

最少 1 名主持人 + 2 名参会 Agent；最多 1 名主持人 + 5 名参会 Agent。

示例：

```text
/council openai:gpt-model openai:gpt-model openai:gpt-model anthropic:claude-model openrouter:another-model
Q001：My-memory 是否应该升级成 AI 规则控制中心？
请分别讨论定位、边界、风险、落地顺序和验收标准。
```

> 上面的模型 ID 只是格式示例，实际 ID 以对应 API/provider 当前可用模型为准。

## 四、默认身份

身份在 `council_roles.json` 里配置：

| 编号 | 默认身份 | 职责 |
|---|---|---|
| A0 | 独立主持人 | 控制议程、检查漏答、门禁、会议纪要 |
| A1 | 独立架构师1 | 给第一套完整独立方案 |
| A2 | 独立架构师2 | 给另一套完整独立方案 |
| A3 | 反方/漏洞审查员 | 找错误假设、漏洞、反例、失败模式 |
| A4 | 工程实施与验收专家 | 检查落地、测试、验收、回归 |
| A5 | 证据与风险专家 | 检查证据、边界条件、残余风险 |

你以后可以只改 JSON 里的身份描述，不需要改调度代码。

## 五、完整流程

### R1：独立盲答

实际启用的参会 Agent 同时收到同一议题，但看不到彼此答案。

每个 Agent 必须直接回答老板的问题，并在末尾给出 `COVERAGE_CHECK`。

### A0 门禁 1

A0 对每个 R1 单独检查：

```text
GATE: PASS
```

或：

```text
GATE: BLOCK
MISSING: 具体漏答项
```

若 BLOCK，系统把 A0 的缺答说明原样交给该 Agent，允许一次定向补答，再检查一次。

若仍不通过，会议状态为 `BLOCKED_R1`，不进入 R2。

### R2：交叉质疑

R1 全部通过后，才开放其他人的答案。

每个 Agent 必须分别写：

```text
[REVIEW:A1]
[REVIEW:A2]
...
```

不能跳过任何同伴。

系统除了 A0 语义检查，还会直接检查这些 `REVIEW` 区块是否真的存在。

### A0 门禁 2

逻辑与 R1 类似。若一次补答后仍有同伴未被回应，状态为 `BLOCKED_R2`，不进入 R3。

### R3：修正

每个 Agent 必须明确输出：

```text
[CHANGED]     看完质疑后修改了什么
[KEPT]        哪些判断仍坚持
[UNRESOLVED]  还剩什么分歧或证据缺口
[FINAL_POSITION] 修正后的最终观点
```

### A0 最终会议纪要

A0 只输出：

最终只保留四类：

1. 共识；
2. 分歧；
3. 缺证据；
4. 待我裁决。

不再额外增加“流程核验”等第五类内容。

不选“赢家”，不替老板拍板。

## 六、输出

一次 Council 会生成：

```text
council.md
council.docx
```

报告中保留：

- 议题；
- A0/A1～A5 身份；
- R1 完整回答；
- 每个 R1 的 A0 门禁结果；
- R2 完整交叉质疑；
- 每个 R2 的 A0 门禁结果；
- R3 修正立场；
- A0 最终会议纪要；
- Token、调用次数和可获得的费用信息。

## 七、API Key

API Key 必须放 GitHub Repository Secrets，禁止写入仓库。

Provider 级 Secret 与旧版一致：

```text
OPENAI_API_KEY
OPENROUTER_API_KEY
ANTHROPIC_API_KEY
GOOGLE_API_KEY
TOKENCLUB_API_KEY
```

如需同一 Provider 给不同席位使用不同 Key，还可以设置：

```text
PANEL_API_KEY_0   # A0
PANEL_API_KEY_1   # A1
...
PANEL_API_KEY_5   # A5
```

Base URL 同样可按席位覆盖：`PANEL_BASE_URL_0`～`PANEL_BASE_URL_5`。

## 八、与旧版是否冲突

不冲突。

- `/ask` 继续走旧工作流；
- `/debate` 继续走旧工作流；
- `/council` 走新工作流；
- 旧 Python 文件保留；
- Council 使用独立 runner、独立 parser、独立 workflow。

因此可以先在 `dev/council-v2.0` 验收，不影响 `main`。

## 九、当前分支说明

`dev/council-v2.0` 是开发验收分支。

只有完成代码核查、Action 实跑和会议报告验收之后，才建议合并回 `main`。
