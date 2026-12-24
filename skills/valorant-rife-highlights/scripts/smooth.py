"""Convert one entire SDR video to a 120 fps MP4. No edit list required."""
import argparse
from fractions import Fraction
from itertools import islice
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
import tempfile
import zlib

from render import FF, probe, require
from setup_rife import DEFAULT, install

HZ = 120


def destination(source):
    stem = source.stem + "_120帧高清丝滑版"
    path = source.with_name(stem + ".mp4")
    i = 1
    while path.exists():
        i += 1
        path = source.with_name(f"{stem}_{i}.mp4")
    return path


def chunk(kind, body):
    crc = zlib.crc32(body, zlib.crc32(kind))
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def save_frame(path, buf, w, h):
    # Filter type 0. Fast, lossless temporary RGB, without a Pillow dependency.
    row = 3 * w
    data = bytearray((row + 1) * h)
    for y in range(h):
        j = y * (row + 1) + 1
        data[j:j+row] = buf[y*row:(y+1)*row]
    with path.open("xb") as out:
        out.write(b"\x89PNG\r\n\x1a\n")
        out.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        out.write(chunk(b"IDAT", zlib.compress(data, 0)))
        out.write(chunk(b"IEND", b""))


def frames(stream, w, h):
    size = 3 * w * h
    while True:
        frame = stream.read(size)
        if not frame:
            return
        require(len(frame) == size, "Incomplete decoded frame")
        yield frame


def batches(stream, w, h, fps, limit):
    # Align each batch to an integral number of output frames. Share the last
    # original with the next batch so that motion continues across boundaries.
    quantum = fps // math.gcd(fps, HZ)
    length = max(quantum, min(fps * 2, 300_000_000 // (3*w*h)) // quantum * quantum)
    it = frames(stream, w, h)
    head = next(it, None)
    require(head is not None, "The file has no decodable frames")
    done = 0
    while done < limit:
        block = [head, *islice(it, length)]
        last = len(block) <= length
        n = len(block) if last else length
        count = min(limit - done, round(n * HZ / fps))
        if last:
            # Pad only the final fractional frame (not an incomplete decode).
            require(limit - done <= count + math.ceil(HZ / fps), "Video ended early")
            count = limit - done
        if count:
            yield block, count, quantum
        done += count
        if last or done >= limit:
            break
        head = block[-1]
        del block


def generate(work, block, count, quantum, w, h, fps, runtime, gpu):
    src, out = work / "input", work / "output"
    src.mkdir()
    out.mkdir()
    guard = set()
    prev = None
    for i, buf in enumerate(block):
        save_frame(src / f"{i:06d}.png", buf, w, h)
        # A downsampled green channel approximates luma for abrupt scope cuts.
        sample = buf[1::3 * max(1, w*h // 4801)]
        if prev is not None and sum(abs(x-y) for x, y in zip(prev, sample)) > 28 * len(sample):
            guard.add(i - 1)
        prev = sample
    # The upstream binary samples at input_count / output_count. Padding
    # both counts to the same ratio prevents drifting on 25 and 50 fps input.
    total = max(len(block), math.ceil(count * fps / HZ), 2)
    total = math.ceil(total / quantum) * quantum
    for i in range(len(block), total):
        shutil.copyfile(src / f"{len(block)-1:06d}.png", src / f"{i:06d}.png")
    target = total * HZ // fps
    if fps < HZ:
        shutil.copytree(runtime / "rife-v4.6", work / "rife-v4.6")
        sp.run([str(runtime / "rife-ncnn-vulkan.exe"), "-m", "rife-v4.6", "-g", str(gpu),
                "-j", "3:2:5", "-i", "input", "-o", "output", "-n", str(target)],
               cwd=work, check=True, stdout=sp.DEVNULL, stderr=sp.PIPE)
        require(len(list(out.glob("*.png"))) == target, "RIFE did not finish the batch.")
    for j in range(count):
        i, frac = divmod(j * fps, HZ)
        if frac == 0 or i in guard or i >= len(block) - 1:
            nearest = min(len(block)-1, i + int(frac >= HZ//2))
            yield src / f"{nearest:06d}.png"
        else:
            yield out / f"{j+1:08d}.png"


def convert(source, runtime, gpu):
    meta = probe(source)
    v = next((s for s in meta["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    require(v is not None, "No video stream")
    require(v.get("color_transfer") not in ("smpte2084", "arib-std-b67"), "HDR is not supported.")
    require(v.get("sample_aspect_ratio") in (None, "N/A", "1:1"), "Expected square pixels.")
    w, h = v["width"], v["height"]
    angle = sum(float(side.get("rotation", 0)) for side in v.get("side_data_list", []))
    if round(angle) % 180 == 90:
        w, h = h, w
    raw_rate = v.get("avg_frame_rate", "0/0")
    rate = float(Fraction(v["r_frame_rate"] if raw_rate == "0/0" else raw_rate))
    require(1 <= rate <= 1000, "Unknown source frame rate")
    fps = min(HZ, round(rate))
    duration = float(v.get("duration") or meta["format"]["duration"])
    lead = max(0, float(v.get("start_time", 0)) - float(meta["format"].get("start_time", 0)))
    limit = round((duration + lead) * HZ)
    require(limit >= 1, "The video is too short.")
    audios = [s for s in meta["streams"] if s["codec_type"] == "audio"]
    if fps < HZ and not runtime.exists() and runtime == DEFAULT.resolve():
        print("Downloading the verified RIFE Windows runtime (412 MiB, first run only).", flush=True)
        install(runtime)
    if fps < HZ:
        for f in ("rife-ncnn-vulkan.exe", "rife-v4.6/flownet.bin", "rife-v4.6/flownet.param"):
            require((runtime / f).is_file(), f"Missing RIFE file: {f}")
    # Keep HD and higher intact, upscale smaller videos to a 1080-pixel short edge.
    scale = max(1, 1080 / min(w, h))
    width, height = (round(x * scale / 2) * 2 for x in (w, h))
    matrix = "auto" if v.get("color_space") not in (None, "unknown") else "bt709"
    decode = FF + ["-i", str(source), "-map", f"0:{v['index']}", "-vf",
                   f"fps={fps}:start_time=0,scale=in_color_matrix={matrix}:out_range=pc,format=rgb24",
                   "-f", "rawvideo", "pipe:1"]
    vf = (f"scale={width}:{height}:flags=lanczos+accurate_rnd:in_range=pc:out_range=tv:"
          "out_color_matrix=bt709,format=yuv420p,setsar=1,unsharp=5:5:0.22:5:5:0")
    with tempfile.TemporaryDirectory(dir=source.parent) as temp:
        result = Path(temp) / "result.mp4"
        encode = FF + ["-f", "image2pipe", "-framerate", "120", "-c:v", "png", "-i", "pipe:0",
                       "-i", str(source), "-map", "0:v:0", "-map", "1:a?", "-vf", vf,
                       "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-g", "240",
                       "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                       "-c:a", "aac", "-b:a", "256k"]
        for index, audio in enumerate(audios):
            if audio["codec_name"] == "aac":
                encode.extend([f"-c:a:{index}", "copy"])
        encode += ["-movflags", "+faststart", str(result)]
        done = 0
        with sp.Popen(decode, stdout=sp.PIPE) as dec, sp.Popen(encode, stdin=sp.PIPE) as enc:
            try:
                for block, count, quantum in batches(dec.stdout, w, h, fps, limit):
                    with tempfile.TemporaryDirectory(dir=temp) as work:
                        for path in generate(Path(work), block, count, quantum, w, h, fps, runtime, gpu):
                            enc.stdin.write(path.read_bytes())
                    done += count
                    print(f"{done}/{limit} frames", flush=True)
                    del block
                while dec.stdout.read(1024 * 1024):
                    pass
                enc.stdin.close()
                require(dec.wait() == 0 and enc.wait() == 0, "FFmpeg failed")
            finally:
                for p in (dec, enc):
                    if p.poll() is None:
                        p.kill()
        streams = probe(result, count=True)["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        require(int(video["nb_read_frames"]) == limit and video["avg_frame_rate"] == "120/1",
                "Frame count or frame rate mismatch")
        tracks = [s for s in streams if s["codec_type"] == "audio"]
        require(len(tracks) == len(audios), "Audio track count mismatch")
        for a, b in zip(audios, tracks):
            if a.get("duration") and b.get("duration"):
                require(abs(float(a["duration"]) - float(b["duration"])) < 0.1,
                        "Audio duration mismatch")
        output = destination(source)
        result.rename(output)
        return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", nargs="?", type=Path)
    parser.add_argument("--rife-dir", type=Path, default=DEFAULT)
    parser.add_argument("--gpu", type=int, default=0)
    args = parser.parse_args()
    try:
        require(os.name == "nt", "Requires Windows.")
        if args.video is None:
            from tkinter import Tk, filedialog
            root = Tk()
            root.withdraw()
            choice = filedialog.askopenfilename(title="选择视频 · 120帧高清丝滑版",
                                               filetypes=[("视频", "*.mp4 *.mkv *.mov *.avi *.webm"),
                                                          ("所有文件", "*.*")])
            root.destroy()
            if not choice:
                raise SystemExit(0)
            args.video = Path(choice)
        print(convert(args.video.resolve(strict=True), args.rife_dir.resolve(), args.gpu))
    except sp.CalledProcessError as error:
        parser.error((error.stderr or b"").decode(errors="replace") or str(error))
    except (ValueError, KeyError, OSError, RuntimeError, ZeroDivisionError) as error:
        parser.error(str(error))
