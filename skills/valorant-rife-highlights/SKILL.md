---
name: valorant-rife-highlights
description: "将用户传入的一段视频完整转换为一个 120 帧高清丝滑版 MP4。适合无畏契约和其他游戏录屏、AI 补帧和视频增强。Windows 上使用 RIFE v4.6 与 FFmpeg。"
---

# 120 帧高清丝滑版

收到视频后，直接使用本技能目录中的脚本，传入该视频路径。

```powershell
python -B "$HOME\.codex\skills\valorant-rife-highlights\scripts\smooth.py" "视频路径"
```

- 默认交付一个成片。整段原速，保留比例和原声，无需选镜头、写清单、加慢动作或另做预览。已有输出会自动编号。
- 完成后核对脚本返回的路径和退出状态，直接给用户一个名为「120帧高清丝滑版」的可点击视频链接。遇到失败说明具体原因，不把未完成的文件当成片。
- 需要 Windows、Python 3.10+、FFmpeg、ffprobe 和 Vulkan 显卡。首次需要补帧时会从 GitHub 下载并校验 RIFE 运行包，约 412 MiB。已有解压目录可用 `--rife-dir` 指定。仅处理方形像素 SDR 视频，临时文件分段清理。
- 只有用户明确要求剪辑或变速时才用 `scripts/render.py` 的清单模式，详见 [高级剪辑](references/editing.md)。
