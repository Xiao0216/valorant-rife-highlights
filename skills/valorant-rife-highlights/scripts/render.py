"""Render a local highlight edit list. Python 3.10+, FFmpeg, Windows RIFE v4.6."""
import argparse
import array
import json
import math
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from setup_rife import DEFAULT

FF = ["ffmpeg", "-nostdin", "-v", "error", "-n"]
RATE = 48000
SAMPLES = RATE // 60


def require(condition, message):
    if not condition:
        raise ValueError(message)


def probe(path, count=False):
    args = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json"]
    return json.loads(sp.check_output(args + (["-count_frames"] if count else []) + [str(path)]))


def timeline(start, frames, fps, marks):
    """Quarter-source-frame ticks per 1/60 s. Each ramp ends back on an original frame."""
    steps, windows = [], []
    head = 0
    normal = fps // 15
    for center, speed in marks:
        require(speed == 0.5 or (fps == 60 and speed == 0.25),
                "Use speed 0.5, or 0.25 on 60 fps input.")
        if fps == 30:
            ramp, hold = [2, 1, 2, 1, 2], [1] * 32
        else:
            ramp = [3] * 6 + [2] * 5
            hold = [1] * 40 if speed == 0.25 else [2] * 16
        curve = ramp + hold + ramp[::-1]
        span = sum(curve) // 4
        left = round((center - start) * fps - span / 2)
        right = left + span
        require(head <= left and right <= frames,
                f"Ramp at {center}s overlaps another ramp or the clip boundary.")
        steps.extend([normal] * ((left - head) * 4 // normal))
        steps.extend(curve)
        windows.append((left, right))
        head = right
    steps.extend([normal] * ((frames - head) * 4 // normal))
    require(sum(steps) == frames * 4, "Timing error")
    return steps, windows


def plan(edit):
    config = json.loads(edit.read_text(encoding="utf-8-sig"))
    shots = []
    size = None
    for clip in config["clips"]:
        path = (edit.parent / clip["file"]).resolve(strict=True)
        meta = probe(path)
        streams = meta["streams"]
        v = next((s for s in streams if s["codec_type"] == "video"), None)
        require(v and v.get("color_transfer") not in {"smpte2084", "arib-std-b67"},
                f"Expected SDR video in {path.name}")
        require(v.get("sample_aspect_ratio") in (None, "N/A", "1:1"), "Use square pixels.")
        w, h = v["width"], v["height"]
        require(w % 2 == h % 2 == 0, "Use even video dimensions.")
        require(size is None or size == (w, h), "Render different resolutions separately.")
        size = (w, h)
        num, den = map(int, v["avg_frame_rate"].split("/"))
        require(den > 0, "Missing frame rate")
        rate = num / den
        fps = min((30, 60), key=lambda n: abs(n - rate))
        require(abs(fps - rate) <= 1, f"Expected ~30/60 fps, got {rate:.2f}")
        start, end = float(clip["in"]), float(clip["out"])
        length = float(v.get("duration") or meta["format"]["duration"])
        require(0 <= start < end <= length + 0.001, f"Invalid range in {path.name}")
        n = round((end - start) * fps)
        require(n >= fps / 2, "Clips must be at least half a second.")
        steps, windows = timeline(start, n, fps, clip.get("slow", []))
        cuts = set(clip.get("protect", []))
        require(all(type(i) is int and 0 <= i < n for i in cuts), "Invalid protected frame.")
        gain = float(clip.get("gain", 1))
        require(0 <= gain <= 4, "gain must be 0 to 4")
        has_audio = any(s["codec_type"] == "audio" for s in streams)
        shots.append(dict(path=path, start=start, fps=fps, n=n, steps=steps, windows=windows,
                          cuts=cuts, gain=gain, audio=has_audio))
    require(shots, "Empty edit")
    return shots, size


def sound(s, last):
    """Resample game sound against the same time map as video, including pitch."""
    total = 2 * len(s["steps"]) * SAMPLES
    if not s["audio"]:
        return bytes(total * 4)
    raw = array.array("f", sp.check_output(FF + [
        "-ss", str(s["start"]), "-t", str(s["n"] / s["fps"] + 0.05), "-i", str(s["path"]),
        "-map", "0:a:0", "-af", "aresample=48000:async=1:first_pts=0", "-ac", "2",
        "-ar", str(RATE), "-f", "f32le", "-"]))
    needed = 2 * (s["n"] * RATE // s["fps"] + 2)
    if len(raw) < needed:
        raw.extend(array.array("f", [0]) * (needed - len(raw)))
    samples = array.array("f")
    pos = 0
    for step in s["steps"]:
        stride = step * (RATE // 4) // s["fps"]
        if stride == SAMPLES:
            samples.extend(raw[pos * 2:(pos + SAMPLES) * 2])
        else:
            for k in range(SAMPLES):
                offset, rem = divmod(k * stride, SAMPLES)
                left = (pos + offset) * 2
                for c in (left, left + 1):
                    samples.append(raw[c] + (raw[c + 2] - raw[c]) * (rem / SAMPLES))
        pos += stride
    require(len(samples) == total, "Audio length mismatch")
    gain = min(s["gain"], 0.95 / max(0.001, max(map(abs, samples))))
    for i in range(total):
        env = min(1, i / 960, (total - 1 - i) / (24000 if last else 1440))
        samples[i] *= env * gain
    return samples.tobytes()


def protect(s, threshold):
    """Measure adjacent luma jumps on the same CFR grid used during extraction."""
    if threshold == 0:
        return
    data = sp.check_output(FF + ["-ss", str(s["start"]), "-i", str(s["path"]),
        "-vf", f"fps={s['fps']}:start_time=0,scale=80:60,format=gray",
        "-frames:v", str(s["n"] + 1), "-f", "rawvideo", "-"])
    for i in range(len(data) // 4800 - 1):
        a = i * 4800
        diff = sum(abs(x - y) for x, y in zip(data[a:a+4800], data[a+4800:a+9600]))
        if diff >= 4800 * threshold:
            s["cuts"].add(i)


def interpolate(work, exe, gpu, start, end, factor):
    """Include one look-ahead original. RIFE maps output j to j / factor."""
    src = work / f"in{start}_{factor}"
    dest = work / f"out{start}_{factor}"
    src.mkdir()
    dest.mkdir()
    for i in range(start, end + 1):
        name = f"{i:06d}.png"
        original = work / "raw" / name
        try:
            os.link(original, src / name)
        except OSError:
            shutil.copyfile(original, src / name)
    count = (end - start + 1) * factor
    sp.run([str(exe), "-m", "rife-v4.6", "-g", str(gpu), "-j", "3:2:5",
            "-i", src.name, "-o", dest.name, "-n", str(count)], cwd=work, check=True)
    require(len(list(dest.glob("*.png"))) == count, "RIFE returned incomplete output")
    return dest


def pictures(s, opts, work):
    raw = work / "raw"
    raw.mkdir()
    n, fps = s["n"], s["fps"]
    protect(s, opts.threshold)
    print("Protected intervals (zero-based):", sorted(s["cuts"]), flush=True)
    sp.run(FF + ["-ss", str(s["start"]), "-i", str(s["path"]),
        "-vf", f"fps={fps}:start_time=0,tpad=stop_mode=clone:stop_duration=0.15,"
               "scale=in_color_matrix=bt709:out_range=pc,format=rgb24",
        "-frames:v", str(n + 1), "-compression_level", "1", "-start_number", "0",
        str(raw / "%06d.png")], check=True)
    require((raw / f"{n:06d}.png").is_file(), "Truncated source")
    for name in ("flownet.param", "flownet.bin"):
        model = work / "rife-v4.6"
        model.mkdir(exist_ok=True)
        shutil.copyfile(opts.rife_dir / "rife-v4.6" / name, model / name)
    exe = opts.rife_dir / "rife-ncnn-vulkan.exe"
    base = opts.fps // fps
    fine = opts.fps // 15
    ranges = []
    if base > 1:
        ranges.append((0, n, base, interpolate(work, exe, opts.gpu, 0, n, base)))
    for i, j in s["windows"]:
        ranges.append((i, j, fine, interpolate(work, exe, opts.gpu, i, j, fine)))
    tick = 0
    for step in s["steps"]:
        for _ in range(opts.fps // 60):
            frame, part = divmod(tick, 8)
            if part == 0 or frame in s["cuts"]:
                yield raw / f"{frame + int(part >= 4):06d}.png"
            else:
                for left, right, factor, folder in ranges:
                    if left <= frame < right and (part * factor) % 8 == 0:
                        index = 1 + (tick - left * 8) * factor // 8
                        yield folder / f"{index:08d}.png"
                        break
                else:
                    raise RuntimeError(f"No frame for tick {tick}")
            tick += step * 120 // opts.fps
    require(tick == n * 8, "Video length mismatch")


def verify(path, hz, frames):
    streams = probe(path, count=True)["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    a = next(s for s in streams if s["codec_type"] == "audio")
    require(v["avg_frame_rate"] == f"{hz}/1" and int(v["nb_read_frames"]) == frames,
            "Video cadence or count mismatch")
    require(abs(float(a["duration"]) - frames / hz) < 0.025, "Audio duration mismatch")


def render(opts, shots, size, temp):
    hz = opts.fps
    count = sum(len(s["steps"]) for s in shots) * hz // 60
    pcm = temp / "audio.f32"
    with pcm.open("wb") as out:
        for i, s in enumerate(shots):
            out.write(sound(s, i == len(shots) - 1))
    height = opts.height or size[1]
    filters = (f"scale=-2:{height}:flags=lanczos+accurate_rnd:in_range=pc:out_range=tv:"
               f"out_color_matrix=bt709,format=yuv420p,setsar=1,unsharp=5:5:{opts.sharp}:5:5:0,"
               f"fade=t=out:st={count/hz-0.2:.6f}:d=0.2")
    output = temp / "result.mp4"
    cmd = FF + ["-f", "image2pipe", "-framerate", str(hz), "-c:v", "png", "-i", "pipe:0",
        "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", str(pcm), "-vf", filters,
        "-c:v", "libx264", "-preset", "medium", "-crf", str(opts.crf), "-g", str(hz*2),
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(output)]
    ai = 0
    with sp.Popen(cmd, stdin=sp.PIPE) as proc:
        for index, s in enumerate(shots):
            print(f"Shot {index+1}/{len(shots)}", flush=True)
            with tempfile.TemporaryDirectory(dir=temp) as folder:
                for frame in pictures(s, opts, Path(folder)):
                    ai += int(frame.parent.name != "raw")
                    proc.stdin.write(frame.read_bytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg encoding failed")
    verify(output, hz, count)
    # On Windows rename fails if the output appeared during rendering.
    output.rename(opts.output)
    print(f"{opts.output} | {count} frames | {ai} interpolated | {count/hz:.3f}s")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("edit", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--fps", type=int, choices=(60, 120), default=120)
    cli.add_argument("--rife-dir", type=Path, default=DEFAULT)
    cli.add_argument("--gpu", type=int, default=0)
    cli.add_argument("--crf", type=int, default=16, choices=range(0, 52))
    cli.add_argument("--sharp", type=float, default=0.22)
    cli.add_argument("--height", type=int)
    cli.add_argument("--threshold", type=float, default=28, help="Luma cut threshold, 0 disables")
    cli.add_argument("--check", action="store_true", help="Check inputs and timing without rendering")
    opts = cli.parse_args()
    try:
        opts.output = opts.output.resolve()
        opts.rife_dir = opts.rife_dir.resolve()
        require(opts.output.suffix.lower() == ".mp4" and not opts.output.exists(),
                "Choose an unused .mp4 output path.")
        require(0 <= opts.sharp <= 1 and 0 <= opts.threshold <= 255, "Invalid filter settings")
        require(opts.height is None or (opts.height > 0 and opts.height % 2 == 0), "Use even height")
        shots, size = plan(opts.edit.resolve(strict=True))
        print(f"{size[0]}x{size[1]} input, {len(shots)} clips, "
              f"{sum(len(s['steps']) for s in shots)/60:.3f}s at {opts.fps} fps")
        if opts.check:
            return
        require(os.name == "nt", "This renderer targets Windows.")
        require(shutil.which("ffmpeg"), "Install FFmpeg and add it to PATH.")
        for name in ("rife-ncnn-vulkan.exe", "rife-v4.6/flownet.param", "rife-v4.6/flownet.bin"):
            require((opts.rife_dir / name).is_file(), "Run setup_rife.py or set --rife-dir.")
        opts.output.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=opts.output.parent) as temp:
            render(opts, shots, size, Path(temp))
    except (ValueError, KeyError, TypeError, OSError, sp.CalledProcessError, RuntimeError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
