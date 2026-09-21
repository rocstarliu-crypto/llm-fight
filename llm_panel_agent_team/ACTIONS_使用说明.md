# LLM-Fight GitHub 云端 AI｜一把 Key 小白版

## 结论

现在 TokenClub 已按你提供的官方 Codex 配置固定为：

- API Base URL：`https://api.tokenclub.hk`
- 调用协议：OpenAI Responses API
- 默认模型：`gpt-5.5`
- GitHub 日常入口：Issue #3
- 输出：Word + Markdown

**你不需要配置 Base URL，不需要配置 Variable，不需要安装 Python，也不需要 PowerShell。**

你唯一需要手工做的一次配置是：

`TOKENCLUB_API_KEY`

因为 GitHub Secrets 是密码区，当前 GitHub 授权接口不允许助手代替你写入真实 Secret。

---

## 唯一一次配置

进入仓库：

**Settings → Secrets and variables → Actions → Repository secrets → New repository secret**

填写：

### Name

```text
TOKENCLUB_API_KEY
```

### Secret

点击 TokenClub 密钥右侧“复制”按钮，把完整的：

```text
sk-xxxxxxxxxxxxxxxxxxxxxxxx
```

原样粘贴。

只粘 Key 本身，不加引号、不加 `Bearer`、不加 `OPENAI_API_KEY=`。

保存后就结束配置。

---

## 以后怎么提问

打开固定入口 Issue #3。

### 单模型咨询

直接评论：

```text
/ask
这里写你的问题
```

系统自动使用：

```text
TokenClub
https://api.tokenclub.hk
Responses API
gpt-5.5
```

生成：

- answer.md
- answer.docx

### 两个 Agent 两轮讨论

直接评论：

```text
/debate
这里写你的讨论主题
```

默认使用同一个 TokenClub Key，启动两个独立的 gpt-5.5 Agent：

第一轮各自独立回答；第二轮匿名查看对方回答并互相质疑、补充、修正。

生成：

- panel.md
- panel.docx

---

## 高级用法（以后再用）

如果以后想指定模型：

```text
/ask tokenclub:gpt-5.5
问题
```

或：

```text
/debate tokenclub:gpt-5.5 openrouter:其他模型ID
主题
```

但第一次使用完全不用管这些。

---

## 你现在只做一件事

1. 新建 Repository Secret。
2. Name = `TOKENCLUB_API_KEY`
3. Secret = TokenClub 复制出来的完整新 Key。
4. 保存。
5. 到 Issue #3 评论：

```text
/ask
1+1为什么等于2？请简单回答。
```

看到自动回复和 answer.docx / answer.md，就代表整个系统配置成功。
