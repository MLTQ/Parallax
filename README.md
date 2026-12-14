![Parallax — Give your videos a little depth.](docs/banner.png)

# Parallax

Turn ordinary videos into stereoscopic 3D, with optional 2× AI upscaling. A Linux desktop app for making side-by-side movies to watch on a virtual cinema screen in your VR headset.

- **Preview the depth.** Inspect the original frame, its depth map, and the two eye views.
- **Dial in the 3D.** Adjust depth strength and export full or half side-by-side video.
- **Add detail.** Upscale with Real-ESRGAN before rendering both eyes.
- **Keep it local.** Run on CUDA or CPU after downloading the models during setup.

![Parallax desktop app with stereo controls and AI upscaling](docs/studio.png)

## See it in motion

![Five-second side-by-side conversion of the Sintel sample](docs/stereo-preview.gif)

A looping preview of the generated left and right eye views. In a headset, choose flat/cinema, side-by-side, left eye first. The included sample is a cropped Sintel trailer excerpt, © Blender Foundation, CC BY 3.0.

![Original export enlarged to match, alongside the 2× Real-ESRGAN export](docs/upscaling-comparison.png)

The same part of a frame at the same display size. Real-ESRGAN runs before stereo rendering so both eyes share the enhanced image. [Sample credits](docs/NOTICE.md)

## Use

1. Launch **Parallax** or run `./build/parallax open` from the project. The included five-second Sintel excerpt is ready to export. Use **Open video…** to choose your own file, or drop it onto the monitor.
2. Move the time slider, set **Depth strength**, and click **Render frame**. Switch between **Source**, **Depth**, and **Stereo**. Light regions in the depth map are closer. The preview always shows both eyes at their natural proportions.
3. For a higher-resolution export, select **2×** under **AI upscaling** and click **Render frame**. The **Stereo** tab shows the enhanced eyes. The output dimensions update as soon as you select the scale.
4. Choose **Full SBS** for full per-eye width or **Half SBS** to squeeze both eyes into the source frame width. Click **Export 3D video…** and choose a new MP4 filename.
5. Open the result in a headset video player. Select a **flat/cinema** screen, **side-by-side**, and **left eye first**. Select full or half SBS to match the export.

Depth strength is the total range of binocular disparity as a percentage of the eye width. The midpoint of the estimated depth range sits at the screen plane. A setting of zero gives identical eye views. The 1.6% default gives a modest effect.

## Build on Linux

Install a C++17 compiler, make, Qt 6 (base, QML, Quick Controls, SVG and D-Bus), an XDG desktop portal, Python with pip and venv, curl, and FFmpeg with libx264. Run the following in this directory.

```sh
git clone https://github.com/MLTQ/Parallax.git
cd Parallax
./bin/setup
./build/parallax open
```

Setup checks the Python inference runtime, creates a per-user virtual environment if needed, downloads the pinned depth model (99 MB) and Real-ESRGAN weights (4.9 MB), verifies their SHA-256 hashes, and builds the desktop application. A new PyTorch installation can require several additional gigabytes. An existing CUDA-enabled PyTorch installation can be used through `PARALLAX_PYTHON`. On Arch, `./bin/install` builds and installs the package with a desktop launcher and the verified models. The packaged app uses the same per-user inference runtime.

With CUDA-enabled PyTorch, automatic device selection chooses the available GPU with the most total VRAM. CPU inference is also supported. The status bar reports the device during processing. `PARALLAX_MODEL` can point to a local directory with the compatible weights and configuration.

## Command line

```sh
./build/parallax inspect input.mp4 --json
./build/parallax preview input.mp4 preview-frames --time 2.5 --strength 1.6
./build/parallax export input.mp4 output_LR_SBS.mp4 --layout full --strength 1.6
./build/parallax export input.mp4 output_2x_LR_SBS.mp4 --upscale 2
./build/parallax export input.mp4 output_LR_HSBS.mp4 --layout half --device cpu
```

Commands emit JSON lines. Export publishes a completed file atomically and refuses existing destinations. Preview writes the source, relative depth map, and stereo still to a new directory. Use `--device cuda:1` to select a specific CUDA device.

## Media support and limits

- Local, FFmpeg-readable SDR video. Rotation and pixel aspect ratio are applied before depth estimation. The base processing frame fits inside 1920 × 1080 or its portrait equivalent. Larger inputs are downsampled first.
- **AI upscaling** defaults to **Off**. At **2×**, local Real-ESRGAN processes the base frame once for both eyes. Its native 4× prediction is averaged to 2×, then the renderer applies stereo disparity. Full SBS can reach 7680 × 2160 from a 1920 × 1080 base. Half SBS gives 3840 × 2160 for the same base. Super-resolution increases render time and can introduce texture or flicker, especially on heavily compressed footage.
- H.264, 8-bit 4:2:0, left/right frame-packing metadata and AAC from the first audio track. Silent videos stay silent. Subtitles and additional audio tracks are omitted.
- Variable-rate sources are sampled against their timestamps and exported at constant cadence, capped at 60 fps. Each frame is processed and written before decoding the next.
- Per-frame depth estimates can flicker. The renderer smooths the depth range within shots, resolves overlapping pixels using depth, and extends nearby background pixels into gaps. Thin edges, fast motion, reflections and large depth settings can expose artifacts.
- Output keeps the source camera’s field of view. VR180, 360° projection, and moving your head around objects require additional scene information.

## Keyboard

| Action | Shortcut |
| --- | --- |
| Open a video | Ctrl+O |
| Render the selected frame | Space |
| Export | Ctrl+Enter |
| Show shortcuts | ? |
| Quit | Q |

## Verification and credits

Run `./bin/test` after setup. The suite exercises the actual QML interface, an import failure, stereo geometry, a real CPU model export, and output protection.

The illustrated banner was generated with AI. The app screenshot and video comparisons show actual Parallax output.

Parallax is MIT-licensed. Depth Anything V2 Small is Apache-2.0. Real-ESRGAN is BSD-3-Clause. The included Sintel excerpt and derived previews are © Blender Foundation, CC BY 3.0. [Credits and source links](docs/NOTICE.md)
