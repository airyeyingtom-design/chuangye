# 安装 Art Director Pro

当前版本 1.2.0。新增八张参考的文字排版分析，以及独立的视频字幕工作流程。

在 Codex 中打开本仓库并新建聊天，即可调用该技能。如需在其他项目安装，把完整的 `art-director-pro` 文件夹放到以下任一位置。

- 当前项目使用：项目目录下的 `.agents/skills/`。
- 同一用户的多个项目使用：在 Windows 文件资源管理器地址栏输入 `%USERPROFILE%`，打开或创建 `.agents\skills`，再复制文件夹。macOS / Linux 对应 `~/.agents/skills/`。

以 Windows 用户级安装为例，最后应看到 `%USERPROFILE%\.agents\skills\art-director-pro\SKILL.md`。遇到同名文件夹先比较版本，避免误覆盖。完成后新开一个 Codex 聊天，在输入框输入 `$` 查找 `art-director-pro`。若未出现，先检查目录层级并重启 Codex。[OpenAI 安装路径说明](https://developers.openai.com/api/reference/cli)

## 直接试用

> $art-director-pro 用我上传的实拍与原 logo 做一张竖版商场展览海报。以天目里的空间感和杂志封面为方向，保留原照主体。排出活动名、时间与地点，导出后检查缩略图和手机尺寸，并列出仍需我确认的事实。

## 单独运行检查脚本

在 `art-director-pro` 目录打开终端，需要 Python 3.10+。

```powershell
python scripts/design_check.py examples/poster.json
```

示例会提示原始照片和 logo 的文件来源未提供，这是示例刻意保留的待核验项。自用时以从实际布局提取的 JSON 替换示例路径，详见技能内的 `references/review.md`。技能会在制作和审稿时按流程调用脚本，单独安装不会启动后台服务。
