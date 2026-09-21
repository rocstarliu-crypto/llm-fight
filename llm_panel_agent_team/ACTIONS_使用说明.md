# GitHub Actions 云端版使用说明

## 结论

这个版本不再依赖你的 Windows 电脑配置 Python 环境。运行发生在 GitHub Actions 的云端机器中：

```text
输入主题 + 选择模型
        ↓
GitHub Actions 自动启动 Ubuntu
        ↓
自动安装 Python + 依赖
        ↓
第1轮：1～2个模型独立回答
        ↓
第2轮：互相匿名评审/反驳
        ↓
自动生成 panel.md / panel.docx
        ↓
保存到 llm_panel_agent_team/output/run_<运行ID>/
        ↓
同时保存为 GitHub Actions Artifact
```

## 一、Key 放在哪里

真实 API Key **不要写在提示词、README、代码或 Run workflow 普通输入框里**。

进入仓库：

**Settings → Secrets and variables → Actions → New repository secret**

按实际使用的厂商添加即可：

| 厂商 | Secret 名称 |
|---|---|
| OpenRouter | `OPENROUTER_API_KEY` |
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Google Gemini | `GOOGLE_API_KEY` |

不使用的厂商不需要添加。

### 一个 Key 能不能跑两个模型？

可以。例如只有一个 OpenRouter Key：

- provider_1 = `openrouter`
- model_1 = 你选择的 OpenRouter 模型A
- provider_2 = `openrouter`
- model_2 = 你选择的 OpenRouter 模型B

两个模型会共用 `OPENROUTER_API_KEY`。

### 如果是两个不同厂商

例如：

- Agent 1：OpenAI
- Agent 2：Anthropic

则分别保存：

- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY`

## 二、如何运行

进入：

**GitHub 仓库 → Actions → LLM Panel - 2 Round Debate → Run workflow**

填写：

| 输入项 | 含义 |
|---|---|
| topic | 你的主题/问题 |
| provider_1 | 第1个模型厂商 |
| model_1 | 第1个模型 ID |
| provider_2 | 第2个模型厂商；只用一个就选 none |
| model_2 | 第2个模型 ID |
| rebut | 是否运行第2轮，建议保持 true |
| output_format | both / md / docx |

点击 **Run workflow** 后，电脑可以关闭。任务在 GitHub Actions 云端执行。

## 三、成功标志

Action 页面应依次通过：

1. Checkout repository
2. Set up Python
3. Install dependencies
4. Run two-round panel
5. Upload result artifact
6. Commit result into output folder

成功后仓库会出现：

```text
llm_panel_agent_team/
└─ output/
   └─ run_<运行ID>/
      ├─ panel.md
      ├─ panel.docx
      └─ RUN_SUMMARY.txt
```

同时 Actions 运行页面底部会有可下载 Artifact：

```text
llm-panel-run-<运行ID>
```

## 四、只有一个模型时

也支持。

第一轮：模型独立回答。

第二轮：因为没有其他模型可互评，程序自动改成“对自己第一轮答案做对抗式复审”，寻找错误、遗漏和过度自信的结论。

真正的“模型互相讨论”建议配置两个模型。

## 五、入口提示词

以后你可以把下面这段交给能够操作 GitHub 的 ChatGPT Work / Codex / GitHub 智能体：

```text
请在 GitHub 仓库 rocstarliu-crypto/llm-fight 中运行
“LLM Panel - 2 Round Debate”工作流。

主题：
【这里写主题】

模型1：
provider = openrouter
model = 【模型ID】

模型2：
provider = openrouter
model = 【模型ID】
（如果只需要一个模型，provider_2=none）

要求：
1. 执行第1轮独立回答；
2. 执行第2轮匿名互评/反驳；
3. output_format=both；
4. API Key 只读取 GitHub Actions Secrets，禁止输出、打印或写入仓库；
5. 运行结束后检查任务状态；
6. 告诉我本次 GitHub Actions run ID；
7. 返回 llm_panel_agent_team/output/run_<run ID>/ 下的 panel.md、panel.docx；
8. 如果失败，读取失败步骤和日志，定位原因后修复工作流再运行。
```

## 六、关于“一次性 Key”

GitHub 的 `workflow_dispatch` 输入框不是专门的密码输入通道，因此不建议把一次性 Key 直接和主题一起填写。

如果你确实只想临时使用某个 Key：

1. 运行前把它保存成对应的 GitHub Actions Secret；
2. 运行 Action；
3. 运行完成后删除或替换该 Secret。

这样 Key 不会进入输出文件和普通运行参数。
