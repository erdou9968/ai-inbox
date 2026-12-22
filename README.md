# ai-inbox

1 句话发给你的 AI，不到 0.1 秒扫完本机所有主流 AI，自动帮你装好**全局 `Alt+C` 一键存文字/文件 + 多 AI 统一收件箱**。

平时在电脑上看到一段好文字、报错日志、聊天摘录，或者要整理几个文件，不用新建文档、不用切来切去到处粘贴——按一下 `Alt+C` 就能直接存进固定文件夹；需要 AI 帮忙处理时，打开任意一个 AI 说一句“读收件”，它就会全量读完干活，干完自动移进 `processed/` 归档，收件箱永远清爽不积灰。

## 1 句话安装

不用折腾复杂配置，直接对你正在用的任意 AI 助手说这句话就行（它会全自动扫描、建目录、接通本机所有 AI 并生成快捷键脚本，中途不会弹选择题打断你）：

```text
帮我安装这个 skill：https://github.com/erdou9968/ai-inbox
```

装完后如果想把收件箱换到别的位置，随时对 AI 说一句“把收件箱换到某某路径”，它会自动同步更新所有 AI 的规则和快捷键脚本。

## 平时怎么用

1. **全场景 `Alt+C` 一键存文字 / 文件（不只给 AI 用）**
   - **Windows**：在任意网页、文档、聊天窗口选中文字，或在资源管理器里复制文件，按 `Alt+C` 立即存进收件箱并弹出圆角小卡片提示保存路径（终端窗口里自动禁用防误触，也不会弄脏你原本的剪贴板）。
   - **macOS**：配合系统「快捷指令」把生成的 `clip2file_mac.sh` 绑一个顺手的快捷键，同样一键落盘并弹窗提示。
   - 平时不找 AI 时，它本身就是顺手的全局摘录与资料暂存箱；需要时也可以直接把文件拖进收件箱文件夹，或在浏览器对话框里把刚存好的 `.md` / 文件拖进去用。
2. **对任意 AI 开口处理**
   - 打开本机任一已接通的 AI，直接说 **“读收件”** 或 **“看收件箱”**。
   - AI 会全量读取收件箱里的待处理文件并按你的要求干活。
   - 平时不提收件箱时，AI 绝不会主动偷读里面的内容。
3. **读完自动归档，绝不积灰**
   - 处理完成后，AI 会立刻把已处理的文件移入 `processed/` 子目录，保证收件箱根目录永远干净。

## 为什么省心

- **不到 0.1 秒全盘扫描**：纯 Python 3.9+ 标准库零依赖，毫秒级识别本机已装的 14 家主流 AI（Antigravity/Gemini、Codex、Claude Code、Cursor、Windsurf、Trae、OpenCode、Kimi Code、Qwen Code、DeepSeek Harness、CodeBuddy、ZCode、MiniMax、WorkBuddy），只给本机实际装过的工具写入规则。
- **不破坏你原本的规则**：写入的共读协议带有 `<!-- ai-inbox:start -->` 与 `<!-- ai-inbox:end -->` 起止标记，换路径或重跑只原地更新标记块，绝不碰你原本写好的其他配置。
- **安全卸载不删数据**：随时对 AI 说“卸载 ai-inbox”，只会清理各家规则里的标记块，**绝不删除你收件箱里的任何个人文件**。

### 多端共用同一个 Skill（可选）

如果你同时用多款 AI 工具，也可以把 `ai-inbox` 放在 `~/.agents/skills/ai-inbox`，再用软链接挂给其他工具，以后更新一份即可：

```bash
# Claude Code
mkdir -p ~/.claude/skills && ln -sfn ~/.agents/skills/ai-inbox ~/.claude/skills/ai-inbox

# Antigravity / Gemini
mkdir -p ~/.gemini/config/skills && ln -sfn ~/.agents/skills/ai-inbox ~/.gemini/config/skills/ai-inbox

# Codex
mkdir -p ~/.codex/skills && ln -sfn ~/.agents/skills/ai-inbox ~/.codex/skills/ai-inbox
```

---

> 小补充：如果平时还有多命令行 AI 互相调用、交叉评审的需求，也可以自行搭配同类工具一起使用。
> 本项目采用 [MIT 协议](LICENSE) 开源。
