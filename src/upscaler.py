"""Tiled Real-ESRGAN inference using the general x4v3 SRVGGNetCompact weights."""
import torch
from torch import nn
from torch.nn import functional as F


class Upscaler(nn.Module):
    def __init__(self, weights, device, dtype):
        super().__init__()
        if not weights.is_file():
            raise ValueError("Real-ESRGAN weights are missing. Run bin/setup-model to enable 2× upscaling.")
        # The released model has 33 feature convolutions and one RGB output convolution.
        layers = []
        for index in range(33):
            layers.extend([nn.Conv2d(3 if index == 0 else 64, 64, 3, padding=1), nn.PReLU(64)])
        layers.append(nn.Conv2d(64, 3 * 4**2, 3, padding=1))
        self.body = nn.Sequential(*layers)
        checkpoint = torch.load(weights, map_location="cpu", weights_only=True)
        self.load_state_dict(checkpoint["params"])
        self.to(device=device, dtype=dtype, memory_format=torch.channels_last).eval()

    def forward(self, rgb):
        h, w = rgb.shape[:2]
        tile = 256
        # Each of the 34 convolutions sees one pixel beyond the previous layer.
        # This halo makes the tile interiors agree with whole-frame inference.
        halo = 34
        output = rgb.new_empty(h * 2, w * 2, 3)
        dtype = self.body[0].weight.dtype
        for y in range(0, h, tile):
            for x in range(0, w, tile):
                top, left = max(y - halo, 0), max(x - halo, 0)
                height, width = min(tile, h - y), min(tile, w - x)
                region = rgb[top:y + height + halo, left:x + width + halo]
                lr = region.permute(2, 0, 1)[None].to(dtype=dtype, memory_format=torch.channels_last) / 255
                restored = F.pixel_shuffle(self.body(lr), 4) + F.interpolate(lr, scale_factor=4, mode="nearest")
                # Average each 2x2 block of the native 4x prediction for an antialiased 2x result.
                restored = F.avg_pool2d(restored.clamp_(0, 1), 2)
                start_y, start_x = (y - top) * 2, (x - left) * 2
                core = restored[0, :, start_y:start_y + height * 2, start_x:start_x + width * 2]
                output[y*2:(y+height)*2, x*2:(x+width)*2] = core.permute(1, 2, 0).mul(255).round().byte()
        return output
