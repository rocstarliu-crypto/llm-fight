# LLM-Fight / AI Council

这是一个把多个大模型组织成“独立思考 → 交叉质疑 → 修正 → 主持收敛”的 GitHub 议事系统。

> 当前开发分支：`dev/council-v2.0`
>
> 原有 `/ask`、`/debate` 功能保留；V2.0 新增 `/council` 主持人议事模式。主分支 `main` 暂不改动，待开发分支验收后再决定是否合并。

## 1. 现在能做什么

| 模式 | 用途 | 模型数量 | 主持人 | 轮次 |
|---|---|---:|---|---|
| `/ask` | 单模型咨询 | 1 | 无 | 1 轮 |
| `/debate` | 两模型独立评审 + 互评 | 2 | 无 | 2 轮 |
| `/council` | 多 Agent 正式议事 | 2–5 名参会 Agent + 1 名主持人 | 有，A0 | R1 独立回答 → 门禁 → R2 交叉质疑 → 门禁 → R3 修正 → 主持纪要 |

因此 V2.0 不是推翻旧版，而是在旧版上增加第三种“正式议事”模式。

## 2. Council 的角色

默认角色由 `llm_panel_agent_team/council_roles.json` 定义：

- **A0 主持人**：不参加方案竞争，只检查是否答全、是否跳题、是否遗漏，并形成最终会议纪要。
- **A1 独立架构师 1**：独立给出完整方案。
- **A2 独立架构师 2**：独立给出另一套完整方案。
- **A3 反方/漏洞审查员**：重点找假设、风险、遗漏和反例。
- **A4 工程实施与验收专家**：重点判断能否落地、如何测试和验收。
- **A5 可选证据/风险专家**：当使用第 5 名参会 Agent 时启用。

角色可以修改，核心调度逻辑不用改。

## 3. Council 固定流程

```text
老板在 GitHub Issue 提出问题
        ↓
/council 启动一次 GitHub Action
        ↓
实际启用的参会 Agent 第一轮隔离式独立回答（R1）
        ↓
A0 主持人逐个检查：是否正面回答、是否漏项
        ↓
有缺答 → 定向补答 → 再检查
        ↓
仍未通过 → BLOCKED，停止进入下一轮
        ↓
全部通过
        ↓
R2：每个 Agent 阅读其他 Agent 的答案并逐一质疑
        ↓
A0 再次门禁检查
        ↓
全部通过
        ↓
R3：每个 Agent 明确“修改了什么 / 坚持什么 / 仍有什么分歧 / 最终立场”
        ↓
A0 只做会议收敛
        ↓
共识 / 分歧 / 缺证据 / 需要老板裁决项
```

关键规则：**当前轮次没有通过主持人门禁，不进入下一轮。**

## 4. 在哪里讨论

讨论入口就是 **GitHub Issue**。

GitHub 仓库负责：代码、规则、会议记录、版本历史；GitHub Actions 负责运行调度程序；各模型通过 API 参加讨论。

不是让几个 AI 自己“跑进 GitHub 聊天”，而是：

```text
Issue → GitHub Actions → 调度器 → 多个 Agent → 主持人 A0 → 结果回写 Issue / Artifact
```

## 5. 如何使用原有模式

### 单模型咨询

在 Issue 评论：

```text
/ask openai:你的模型ID
你的问题
```

### 两模型辩论

```text
/debate openai:模型A openrouter:模型B
你的问题
```

原有使用说明见：`llm_panel_agent_team/ACTIONS_使用说明.md`。

## 6. 如何使用 Council V2.0

在 Issue 评论中，第一行格式为：

```text
/council 主持人模型 A1模型 A2模型 [A3模型] [A4模型] [A5模型]
```

最少：1 名主持人 + 2 名参会 Agent。
最大：1 名主持人 + 5 名参会 Agent。

示例：

```text
/council openai:主持模型 openai:专家模型1 openai:专家模型2 anthropic:专家模型3 openrouter:专家模型4
请讨论：My-memory 应该如何升级为 AI 规则控制中心？
要求逐项回答架构、风险、落地顺序和验收标准。
```

运行时只启动 **一次 Action**，内部完成所有轮次，避免每个 Agent 每说一句都触发一次 Action。

详细说明见：`llm_panel_agent_team/COUNCIL_使用说明.md`。

## 7. API Key

API Key 必须放在 GitHub Repository Secrets 中，不能写进代码或 README。

支持的 Provider 与旧版一致：

- `openai`
- `openrouter`
- `anthropic`
- `google`
- `tokenclub`

Council 支持 provider 级 Key，也支持 `PANEL_API_KEY_0`～`PANEL_API_KEY_5` 对单独席位覆盖。

## 8. 主要文件

```text
llm-fight/
├─ README.md                               # 你现在看的总说明
├─ .github/workflows/
│  ├─ llm-panel-issue-chat.yml             # 原 ask/debate
│  └─ llm-council.yml                      # 新 Council V2.0
└─ llm_panel_agent_team/
   ├─ llm_panel_agent_team.py              # 原本地多模型程序
   ├─ action_panel_runner.py                # 原云端 ask/debate
   ├─ parse_issue_command.py                # 原命令解析
   ├─ council_runner.py                     # 新多 Agent 议事引擎
   ├─ parse_council_command.py              # 新 /council 解析器
   ├─ council_roles.json                    # A0–A5 默认身份
   ├─ COUNCIL_使用说明.md                   # V2.0 详细使用说明
   └─ output/                               # 旧模式输出目录
```

## 9. V2.0 与原版本的关系

V2.0 必须同时满足：

1. 不删除 `/ask`。
2. 不删除 `/debate`。
3. 不修改旧模式的调用逻辑。
4. 新增 `/council`，与旧工作流并列存在。
5. Council 有独立主持人 A0。
6. R1 必须隔离独立回答。
7. R1/R2 都有主持门禁和一次定向补答机会。
8. 门禁仍失败时停止，不假装“已达成共识”。
9. R3 后主持人只汇总，不替老板裁决。
10. 最终保留完整 Markdown/Word 会议记录和 GitHub Action 日志。

## 10. 当前开发状态

- `main`：现有稳定功能，未覆盖。
- `dev/council-v2.0`：Council V2.0 开发与验收分支。
- 当前目标：代码写入 → 语法检查 → GitHub Actions 实跑 → 检查会议报告 → 再决定是否合并。

**最终原则：不是“几个 AI 自由聊天”，而是“独立思考 + 强制交叉质疑 + 主持门禁 + 人类最终裁决”。**
