import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import engine


class StereoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine.load_tools()

    def test_near_object_moves_in_front_of_screen(self):
        torch = engine.torch
        rgb = torch.zeros((4, 80, 3), dtype=torch.uint8)
        rgb[:, 30:42, 0] = 255
        depth = rgb[..., 0].float() / 255
        left = engine.Stereo.eye(rgb, depth, (depth - .5) * 8)
        right = engine.Stereo.eye(rgb, depth, (.5 - depth) * 8)
        self.assertEqual(left[0, :, 0].nonzero()[0].item(), 34)
        self.assertEqual(right[0, :, 0].nonzero()[0].item(), 26)
        self.assertTrue(torch.equal(engine.Stereo.eye(rgb, depth, depth * 0), rgb))

    def test_tiled_upscale_matches_whole_frame(self):
        from upscaler import Upscaler
        torch, F = engine.torch, engine.F
        torch.set_num_threads(4)
        model = Upscaler(ROOT / "build/model/realesr-general-x4v3.pth", "cpu", torch.float32)
        rgb = torch.randint(256, (24, 300, 3), dtype=torch.uint8,
                            generator=torch.Generator().manual_seed(42))
        with torch.inference_mode():
            tiled = model(rgb)
            lr = rgb.permute(2, 0, 1)[None].float() / 255
            restored = F.pixel_shuffle(model.body(lr), 4) + F.interpolate(lr, scale_factor=4, mode="nearest")
            expected = F.avg_pool2d(restored.clamp(0, 1), 2)[0].permute(1, 2, 0).mul(255).round()
        self.assertEqual(tuple(tiled.shape), (48, 600, 3))
        self.assertLessEqual((tiled.float() - expected).abs().max().item(), 1)

    def test_real_model_half_sbs_with_fractional_fps(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            src, out = path / "moving image.mp4", path / "stereo export.mp4"
            subprocess.run([engine.tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i",
                            "testsrc2=s=128x80:r=24000/1001", "-frames:v", "3", "-c:v", "libx264",
                            str(src)], check=True)
            digest = hashlib.sha256(src.read_bytes()).hexdigest()
            binary = ROOT / "build/parallax"
            run = subprocess.run([binary, "export", src, out, "--layout", "half", "--device", "cpu"],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout.splitlines()[-1])["frames"], 3)
            info = engine.probe(out)
            self.assertEqual((info["width"], info["height"], info["fps"]), (128, 80, "24000/1001"))
            self.assertIsNone(info["audio"])
            raw = subprocess.check_output([engine.tool("ffmpeg"), "-loglevel", "error", "-i", str(out),
                                           "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            frame = engine.np.frombuffer(raw, dtype="uint8").reshape(80,128,3)
            self.assertFalse(engine.np.array_equal(frame[:, :64], frame[:, 64:]))
            upscaled = path / "2x half.mp4"
            run = subprocess.run([binary, "export", src, upscaled, "--layout", "half", "--upscale", "2",
                                  "--device", "cpu"], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            info = engine.probe(upscaled)
            self.assertEqual((info["width"], info["height"], info["fps"]), (256, 160, "24000/1001"))
            self.assertEqual(json.loads(run.stdout.splitlines()[-1])["frames"], 3)
            old = out.read_bytes()
            retry = subprocess.run([binary, "export", src, out], capture_output=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertEqual(old, out.read_bytes())
            self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), digest)
            self.assertFalse(list(path.glob(".parallax-*")))


if __name__ == "__main__":
    unittest.main()
