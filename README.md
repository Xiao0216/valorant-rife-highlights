# 无畏契约 RIFE 高光剪辑

一个面向 Windows 的 Codex Skill。让 Codex 从录屏中选取瞬狙、爆头和连杀，用 RIFE v4.6 补帧，命中前后逐步减速，再回到原速。保留画面比例、游戏原声及 HUD。转场附近可以跳过 AI 插值，减少开镜变形。

| 默认输出 | 设定 |
| --- | --- |
| 视频 | 120 fps，H.264，CRF 16，BT.709，原尺寸 |
| 画面 | 亮度轻锐化 0.22，片尾淡出 0.2 秒 |
| 声音 | AAC 256 kbps，48 kHz，随慢动作变速变调 |
| 输入 | 约 30 或 60 fps 的 SDR 录屏，同一清单使用相同分辨率 |
| 慢动作 | 半速，60 fps 输入另支持四分之一速 |

## 安装

准备 Windows 10/11、Python 3.10+、带 libx264 的 [FFmpeg 和 ffprobe](https://ffmpeg.org/download.html)、支持 Vulkan 的显卡。将 Python 与 FFmpeg 放入 PATH。脚本只用 Python 标准库。

1. 从 GitHub Releases 下载 `valorant-rife-highlights-v1.0.0.zip`，解压后把 `valorant-rife-highlights` 文件夹放到 `%USERPROFILE%\.codex\skills\`。也可从本仓库复制 [skills/valorant-rife-highlights](skills/valorant-rife-highlights)。
2. 打开 PowerShell，运行以下命令。安装器从 [nihui 的 Windows Release](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029) 下载约 412 MiB 的 ZIP，核对 SHA-256 后仅解压需要的文件和许可。已有同版本运行目录可跳过这一步，渲染时指定 `--rife-dir`。
3. 重新打开 Codex，进入素材目录，按下方方式调用。

```powershell
$skill = Join-Path $HOME '.codex\skills\valorant-rife-highlights'
python "$skill\scripts\setup_rife.py"
```

## 直接告诉 Codex

> 用 $valorant-rife-highlights 从录屏里挑几段连杀，剪成 20 秒左右的 120 帧集锦。普通移动保持原速，最后一枪做四分之一速，保留游戏原声。

Codex 负责选镜头并编写清单。也可以手动把以下内容保存为 `edit.json`，替换成自己的文件名和原片时间点。示例在第 12 至 16 秒中选取 4 秒，把第 13.1 秒附近降到半速。

```json
{"clips":[{"file":"round.mp4","in":12,"out":16,"slow":[[13.1,0.5]]}]}
```

```powershell
python "$skill\scripts\render.py" .\edit.json .\highlights.mp4 --check
python "$skill\scripts\render.py" .\edit.json .\highlights.mp4
```

适合高刷显示器的版本默认输出 120 fps。通过 `--fps 60` 生成兼容版。时间点、手动保护帧和输出设置详见 [SKILL.md](skills/valorant-rife-highlights/SKILL.md)。

## 画质和隐私

- 补帧会估算运动。高速甩枪、闪光、准星和瞄准镜边缘可能变形。建议先试短片，再调整保护帧。
- 处理时把每个镜头分解为 PNG，临时文件放在输出盘。1440p 高刷项目建议预留至少 10 GB，根据最长镜头增加。已有成片不会被覆盖。
- 渲染脚本不上传视频。仓库与发布包不含录屏、模型、第三方程序或凭据。上游软件及权重遵循各自的许可条款。本项目与 Riot Games 无隶属关系。

## 验证

`python -m unittest discover -s tests` 可在不使用 GPU 的情况下检查变速时间线和静音轨。完整导出会通过 ffprobe 解码检查目标帧数、帧率和音视频时长。
