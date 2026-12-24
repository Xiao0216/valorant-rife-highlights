# 120 帧高清丝滑版

**传入一个视频，得到一个 `原文件名_120帧高清丝滑版.mp4`。**

[下载 Windows 版](https://github.com/Xiao0216/valorant-rife-highlights/releases/latest) · [Codex Skill](skills/valorant-rife-highlights/SKILL.md)

解压后，把视频拖到 **120fps.cmd** 上，或双击它选择视频。成片保存在原视频旁边，已有文件会自动避开。

在 Codex 里使用时，将解压得到的 `valorant-rife-highlights` 文件夹放进 `%USERPROFILE%\.codex\skills\`，重新打开 Codex，发送视频并说「转成 120 帧高清丝滑版」。

## 处理方式

- 全片原速，保留画面比例和原声，无声视频保持无声。AAC 音轨直接复制。
- 使用 RIFE v4.6 补帧，突然切镜时优先保留原帧。短边不足 1080 的视频等比放大，更高清的保留原分辨率。H.264 CRF 16 编码，轻度锐化。
- 文件在本机分段处理。快速甩枪、闪光和透明特效仍可能出现重影。插值和放大无法恢复原本没有录下的细节。

## 运行环境

Windows 10/11、Python 3.10+、[FFmpeg 与 ffprobe](https://ffmpeg.org/download.html) 和支持 Vulkan 的显卡。将 Python 和 FFmpeg 加入 PATH，双击选文件需要 Python 自带的 Tk。首次补帧自动下载并校验 [RIFE Windows 运行包](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)，约 412 MiB。请在输出盘预留数 GB 空间。支持方形像素 SDR 视频。

命令行也只需要传一个文件。

```powershell
python .\scripts\smooth.py "D:\Videos\game.mp4"
```

需要手动选镜头或局部慢动作时，仍可使用[高级剪辑模式](skills/valorant-rife-highlights/references/editing.md)。

本项目与 Riot Games 无隶属关系。第三方工具和模型遵循各自许可。
