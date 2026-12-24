---
name: valorant-rife-highlights
description: "在 Windows 上用 RIFE v4.6 和 FFmpeg 剪辑无畏契约或其他 FPS 录屏。适合 120 帧高刷集锦、局部变速、击杀慢放和原声同步，也能导出 60 帧版。Use for local gameplay highlight edits and AI frame interpolation."
---

# 无畏契约 RIFE 高光剪辑

使用本目录下的脚本。剪辑清单、预览、成片存放在用户的项目中，保留原片。默认交付 120 fps MP4，优先遵循用户指定的帧率、镜头及风格。

## 选镜头

1. 用 ffprobe 检查尺寸、帧率、时长和音轨。渲染器面向约 30 或 60 fps、方形像素、偶数尺寸的 BT.709 SDR 录屏。不同分辨率分开导出，或先按用户要求等比缩放并补边。保留准星、击杀信息和小地图。
2. 已给时间点时直接使用。否则先按每 2 至 4 秒一帧生成缩略图，再在候选段以每秒 6 至 12 帧确认开火、命中、击杀反馈。多杀保留连贯动作，删去等待和计分板。只在关键瞬间放慢，普通移动保持原速。清单中的选点由你完成。
3. 在项目中写 UTF-8 的 `edit.json`。以下是两个片段的格式示例，按素材替换文件名和时间。

```json
{
  "clips": [
    {"file":"round.mp4","in":12.0,"out":15.5,"slow":[[13.1,0.5]],"protect":[65]},
    {"file":"final.mp4","in":2.0,"out":6.0,"slow":[[4.2,0.25]],"gain":0.95}
  ]
}
```

- 文件路径相对清单。时间使用原片绝对秒数，`out` 为结束点。每段至少 0.5 秒。`slow` 按时间升序，每项为命中时刻和最低速度。中心两侧各留约 0.21 秒，两个中心间隔至少约 0.42 秒。可省略慢动作。
- 60 帧素材可用 0.5 倍和 0.25 倍，30 帧素材用 0.5 倍。音高随变速自然下降，无声片段补静音。可选 `gain` 从 0 到 4，默认 1。
- `protect` 按片段从零开始的源帧编号填写。在第 i 帧与 i+1 帧间使用最近的真实帧，适合突然开镜、退镜、闪白和硬切。默认也会检测亮度突变。单独切段可防止跨镜补帧。

## 运行和验收

需要 Windows、Python 3.10+、带 libx264 的 FFmpeg 和 ffprobe，以及可运行 Vulkan 的显卡。先查找已安装的 RIFE v4.6。默认位置为 `%LOCALAPPDATA%\valorant-rife\rife-ncnn-vulkan-20221029-windows`。已有解压目录可用 `--rife-dir` 指定，缺少运行文件时用 `python <技能目录>/scripts/setup_rife.py` 下载并校验上游压缩包，约 412 MiB。素材只在本机处理。

```powershell
$script = Join-Path $HOME '.codex\skills\valorant-rife-highlights\scripts\render.py'
python $script .\edit.json .\highlights.mp4 --check
python $script .\edit.json .\highlights.mp4 --fps 120
```

若安装位置不同，按实际目录改写脚本路径。`--check` 只检查素材和时间表。默认沿用原尺寸、锐化 0.22、H.264 CRF 16 和 AAC 256k。可加 `--height 1080` 等比缩放，`--sharp 0` 关闭锐化，`--fps 60` 输出兼容版，`--gpu 1` 选择第二张卡。不要把复制帧当作 RIFE 输出。

中间 PNG 按镜头清理，预留数 GB 空间。先试一个短镜头。检查枪口、准星、瞄准镜和击杀提示，遇到扭曲时增加对应的 `protect` 帧或调低 `--threshold`，误判过多时调高，设为 0 则只使用手动保护。调整后用新文件名渲染。脚本会解码核查帧数、帧率和音视频时长。向用户交付成片路径、时长、帧率和已知瑕疵。
