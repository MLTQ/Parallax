"""Parallax media worker. The desktop app and CLI consume the same JSON events."""
import argparse
from contextlib import contextmanager, ExitStack
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time


def event(kind, **values):
    print(json.dumps({"event": kind, **values}), flush=True)


def tool(name):
    override = os.environ.get("PARALLAX_" + name.upper())
    # Arch's FFmpeg ships libx264. A custom multimedia build earlier on PATH may omit it.
    path = override or ("/usr/bin/" + name if Path("/usr/bin", name).is_file() else shutil.which(name))
    if not path:
        raise ValueError(f"Install {name} to process videos.")
    return path


def number(value, default=0):
    try:
        result = float(Fraction(str(value).replace(":", "/")))
        return result if math.isfinite(result) else default
    except (ValueError, ZeroDivisionError):
        return default


def probe(path):
    if not path.is_file():
        raise ValueError("Choose a local video file.")
    raw = subprocess.run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=30)
    if raw.returncode:
        raise ValueError(raw.stderr.strip() or "This file could not be read.")
    data = json.loads(raw.stdout)
    stream = next((s for s in data["streams"] if s["codec_type"] == "video"
                   and not s.get("disposition", {}).get("attached_pic")), None)
    if not stream:
        raise ValueError("This file contains no video track.")
    if stream.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise ValueError("This version supports SDR video. Tone-map this HDR source to SDR first.")
    w, h = stream["width"], stream["height"]
    w *= number(stream.get("sample_aspect_ratio"), 1) or 1
    angle = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    if round(angle / 90) % 2:
        w, h = h, w
    scale = min(1, 1920 / max(w, h), 1080 / min(w, h))
    width, height = (max(2, round(x * scale / 2) * 2) for x in (w, h))
    fps = stream.get("avg_frame_rate")
    if number(fps) <= 0:
        fps = stream.get("r_frame_rate")
    if number(fps) <= 0:
        raise ValueError("Could not determine the source frame rate.")
    # A constant-frame-rate export follows source time even with phone/camera VFR input.
    fps = str(min(Fraction(fps), Fraction(60)).limit_denominator(100000))
    duration = number(stream.get("duration")) or number(data["format"].get("duration"))
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    start = number(stream.get("start_time"))
    return dict(width=width, height=height, fps=fps, duration=duration, video=stream["index"],
                audio=audio["index"] if audio else None, codec=stream["codec_name"].upper(),
                audio_offset=number(audio.get("start_time"), start) - start if audio else 0)


def decode_command(path, info, width, height, seek=0, one=False):
    args = [tool("ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error"]
    if seek:
        args += ["-ss", str(seek)]
    filters = [f"scale={width}:{height}:flags=bicubic", "setsar=1"]
    if not one:
        filters.insert(0, "setpts=PTS-STARTPTS")
        filters.insert(1, "fps=" + info["fps"] + ":start_time=0:round=near:eof_action=pass")
    args += ["-i", str(path), "-map", f'0:{info["video"]}', "-vf", ",".join(filters)]
    if one:
        args += ["-frames:v", "1"]
    return args


def still(path, info, second, output, full_resolution=False):
    scale = 1 if full_resolution else min(1, 1080 / max(info["width"], info["height"]))
    w, h = (max(2, round(info[k] * scale / 2) * 2) for k in ("width", "height"))
    args = decode_command(path, info, w, h, second, True)
    result = subprocess.run(args + ["-y", str(output)], capture_output=True)
    if result.returncode or not output.is_file() or not output.stat().st_size:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "No frame at this time.")
    return w, h


def load_tools():
    global torch, F, np, Image
    try:
        import torch
        import torch.nn.functional as F
        import numpy as np
        from PIL import Image
        from transformers import DepthAnythingForDepthEstimation
    except (ImportError, OSError, RuntimeError) as exc:
        raise ValueError(f"Could not load the inference runtime. Run bin/setup in the project. {exc}") from exc
    return DepthAnythingForDepthEstimation


class Stereo:
    def __init__(self, model, device, upscale=1):
        model_class = load_tools()
        if device == "auto":
            device = "cpu"
            if torch.cuda.is_available():
                index = max(range(torch.cuda.device_count()),
                            key=lambda i: torch.cuda.get_device_properties(i).total_memory)
                device = f"cuda:{index}"
        self.device = torch.device(device)
        if self.device.type == "cpu":
            torch.set_num_threads(min(8, torch.get_num_threads()))
        self.dtype = torch.float16 if self.device.type == "cuda" else torch.float32
        if not (model / "model.safetensors").is_file():
            raise ValueError("Depth model is missing. Run bin/setup-model to download it.")
        event("status", message="Loading depth model", device=self.device_name)
        self.net = model_class.from_pretrained(str(model), local_files_only=True,
                                               use_safetensors=True).to(self.device, self.dtype).eval()
        self.mean = torch.tensor([.485, .456, .406], device=self.device).view(1, 3, 1, 1)
        self.std = torch.tensor([.229, .224, .225], device=self.device).view(1, 3, 1, 1)
        self.bounds = self.previous = None
        self.upscaler = None
        if upscale == 2:
            from upscaler import Upscaler
            self.upscaler = Upscaler(model / "realesr-general-x4v3.pth", self.device, self.dtype)

    @property
    def device_name(self):
        return torch.cuda.get_device_name(self.device) if self.device.type == "cuda" else "CPU"

    def depth(self, rgb):
        h, w = rgb.shape[:2]
        factor = min(518 / min(h, w), 770 / max(h, w))
        size = tuple(max(14, round(x * factor / 14) * 14) for x in (h, w))
        pixels = rgb.permute(2, 0, 1)[None].float() / 255
        small = F.interpolate(pixels, size=size, mode="bicubic", align_corners=False, antialias=True)
        data = ((small.clamp(0, 1) - self.mean) / self.std).to(self.dtype)
        depth = self.net(pixel_values=data).predicted_depth.float()
        bounds = torch.quantile(depth[0, ::4, ::4].reshape(-1),
                                torch.tensor([.02, .98], device=self.device))
        signature = F.adaptive_avg_pool2d(small, (12, 16))
        if self.previous is not None and (signature - self.previous).abs().mean().item() < .15:
            bounds = self.bounds.lerp(bounds, .15)
        self.bounds, self.previous = bounds, signature
        normalized = ((depth - bounds[0]) / (bounds[1] - bounds[0]).clamp_min(1e-4)).clamp(0, 1)
        return F.interpolate(normalized[:, None], size=(h, w), mode="bilinear",
                             align_corners=False)[0, 0]

    @staticmethod
    def eye(rgb, depth, shift):
        """Forward-project each row, resolving collisions toward the nearer surface."""
        h, w = depth.shape
        x = torch.arange(w, device=depth.device).expand(h, w)
        target = (x + shift).clamp(0, w - 1)
        base = target.floor().long()
        frac = target - base
        indices = (base, (base + 1).clamp_max(w - 1))
        weights = (1 - frac, frac)
        z = torch.full_like(depth, -1)
        for idx, weight in zip(indices, weights):
            z.scatter_reduce_(1, idx, torch.where(weight > .001, depth, -1), reduce="amax")
        values = torch.zeros((h, w, 3), device=depth.device)
        total = torch.zeros_like(depth)
        for idx, weight in zip(indices, weights):
            weight = weight * (depth >= z.gather(1, idx) - .035)
            total.scatter_add_(1, idx, weight)
            values.scatter_add_(1, idx[..., None].expand(-1, -1, 3), rgb * weight[..., None])
        values /= total.clamp_min(1e-6)[..., None]
        # At a disocclusion, extend the background from the more distant valid edge.
        valid = total > .001
        left = torch.where(valid, x, -1).cummax(1).values
        right = torch.where(valid, x, w).flip([1]).cummin(1).values.flip([1])
        ldepth = z.gather(1, left.clamp_min(0))
        rdepth = z.gather(1, right.clamp_max(w - 1))
        fill = torch.where((left >= 0) & ((right >= w) | (ldepth <= rdepth)), left, right)
        return values.gather(1, fill.clamp(0, w - 1)[..., None].expand(-1, -1, 3)).round().byte()

    def render(self, rgb, strength, layout):
        rgb = torch.from_numpy(rgb).to(self.device)
        depth = self.depth(rgb)
        if self.upscaler is not None:
            rgb = self.upscaler(rgb)
            depth = F.interpolate(depth[None, None], size=rgb.shape[:2], mode="bilinear",
                                  align_corners=False)[0, 0]
        # Relative inverse depth increases toward the viewer. The left eye sees
        # nearby features displaced to the right, the right eye to the left.
        shift = (depth - .5) * (strength / 200) * rgb.shape[1]
        left, right = (self.eye(rgb, depth, offset) for offset in (shift, -shift))
        if layout == "half":
            def squeeze(eye):
                return F.interpolate(eye.permute(2, 0, 1)[None].float(),
                                     size=(eye.shape[0], eye.shape[1] // 2), mode="area")[0].permute(1, 2, 0).round().byte()
            left, right = squeeze(left), squeeze(right)
        return torch.cat((left, right), dim=1).cpu().numpy(), depth


@contextmanager
def child(command, **kwargs):
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stderr=errors, **kwargs)
        try:
            yield process
            if process.wait() != 0:
                errors.seek(0)
                raise ValueError(errors.read().decode(errors="replace").strip() or "FFmpeg failed.")
        except BrokenPipeError as exc:
            process.wait()
            errors.seek(0)
            raise ValueError(errors.read().decode(errors="replace").strip() or "Encoder stopped.") from exc
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            for pipe in (process.stdin, process.stdout):
                if pipe:
                    pipe.close()


def export(args, info):
    dest = args.output.absolute()
    if dest.suffix.lower() != ".mp4":
        raise ValueError("Use an .mp4 destination.")
    if dest.exists() or dest.is_symlink():
        raise ValueError("That destination already exists. Choose a new filename.")
    if not dest.parent.is_dir():
        raise ValueError("The destination folder does not exist.")
    engine = Stereo(args.model, args.device, args.upscale)
    w, h = info["width"], info["height"]
    out_w = w * args.upscale * (2 if args.layout == "full" else 1)
    out_h = h * args.upscale
    decoder = decode_command(args.input, info, w, h) + ["-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    encoder = [tool("ffmpeg"), "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
               "-pixel_format", "rgb24", "-video_size", f"{out_w}x{out_h}", "-framerate", info["fps"], "-i", "pipe:0"]
    if info["audio"] is not None:
        offset = info["audio_offset"]
        filters = ["asetpts=PTS-STARTPTS"]
        if offset > 0:
            filters.append(f"adelay={round(offset * 1000)}:all=1")
        elif offset < 0:
            filters += [f"atrim=start={-offset}", "asetpts=PTS-STARTPTS"]
        filters.append("apad")
        encoder += ["-i", str(args.input), "-map", "0:v:0", "-map", f'1:{info["audio"]}',
                    "-af", ",".join(filters), "-c:a", "aac", "-b:a", "192k", "-shortest"]
    encoder += ["-map_metadata", "-1", "-map_chapters", "-1", "-c:v", "libx264", "-crf", "18",
                "-preset", "veryfast", "-pix_fmt", "yuv420p", "-x264-params", "frame-packing=3",
                "-movflags", "+faststart"]
    with tempfile.TemporaryDirectory(prefix=".parallax-", dir=dest.parent) as folder:
        temp = Path(folder, "stereo.mp4")
        count = 0
        last_event = 0
        with ExitStack() as stack, torch.inference_mode():
            dec = stack.enter_context(child(decoder, stdout=subprocess.PIPE))
            enc = stack.enter_context(child(encoder + [str(temp)], stdin=subprocess.PIPE))
            while True:
                frame = dec.stdout.read(w * h * 3)
                if not frame:
                    break
                if len(frame) != w * h * 3:
                    raise ValueError("Decoder returned an incomplete frame.")
                rgb = np.frombuffer(frame, dtype=np.uint8).reshape(h, w, 3).copy()
                pair, _ = engine.render(rgb, args.strength, args.layout)
                enc.stdin.write(memoryview(pair))
                count += 1
                if time.monotonic() - last_event >= .3:
                    event("progress", frames=count, seconds=count / number(info["fps"]),
                          duration=info["duration"], device=engine.device_name)
                    last_event = time.monotonic()
            enc.stdin.close()
        if not count:
            raise ValueError("No video frames could be decoded.")
        # Atomic no-clobber publish on Linux, including common removable filesystems.
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.renameat2(-100, os.fsencode(temp), -100, os.fsencode(dest), 1) != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err), str(dest))
        event("done", output=str(dest), frames=count, width=out_w, height=out_h,
              device=engine.device_name)


def main():
    parser = argparse.ArgumentParser(description="Convert ordinary video to headset-ready side-by-side 3D.")
    parser.add_argument("action", choices=["inspect", "preview", "export"])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--json", action="store_true", help="Emit JSON lines (default).")
    parser.add_argument("--model", type=Path, default=Path(os.environ.get("PARALLAX_MODEL", Path(__file__).parent.parent / "build/model")))
    parser.add_argument("--device", default="auto", help="auto, cpu, cuda, or cuda:N")
    parser.add_argument("--strength", type=float, default=1.6, help="Stereo disparity range as a percentage of eye width (0–4).")
    parser.add_argument("--upscale", type=int, choices=(1, 2), default=1,
                        help="Use 2 for local Real-ESRGAN super-resolution before stereo rendering.")
    parser.add_argument("--layout", choices=["full", "half"], default="full")
    parser.add_argument("--time", type=float, default=0, help="Preview frame time in seconds.")
    args = parser.parse_args()
    if not 0 <= args.strength <= 4 or not 0 <= args.time < math.inf:
        raise ValueError("Depth strength must be 0–4 and preview time must be nonnegative.")
    args.input = args.input.resolve()
    info = probe(args.input)
    if args.action == "inspect":
        event("info", **info)
    elif args.output is None:
        raise ValueError("Choose an output path.")
    elif args.action == "preview":
        if args.output.exists():
            raise ValueError("The preview folder already exists. Choose a new directory.")
        args.output.mkdir()
        try:
            still(args.input, info, args.time, args.output / "source.png", full_resolution=args.upscale == 2)
            engine = Stereo(args.model, args.device, args.upscale)
            rgb = np.asarray(Image.open(args.output / "source.png").convert("RGB")).copy()
            with torch.inference_mode():
                pair, depth = engine.render(rgb, args.strength, "full")
            Image.fromarray(pair).save(args.output / "stereo.jpg", quality=92)
            Image.fromarray(depth.mul(255).byte().cpu().numpy()).save(args.output / "depth.png")
            event("done", output=str(args.output), device=engine.device_name)
        except BaseException:
            shutil.rmtree(args.output, ignore_errors=True)
            raise
    else:
        export(args, info)


if __name__ == "__main__":
    def cancelled(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, cancelled)
    try:
        main()
    except KeyboardInterrupt:
        print('{"error":"Cancelled"}', file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        sys.exit(1)
