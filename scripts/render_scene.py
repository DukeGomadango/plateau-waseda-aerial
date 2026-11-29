"""Blender headless GPU rendering script for PLATEAU aerial scenes.

Usage:
    blender -b scene.blend -P scripts/render_scene.py -- \
        --output-dir /content/drive/MyDrive/plateau/renders \
        --config config/render_config.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import bpy


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments passed after '--' to Blender."""
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    parser = argparse.ArgumentParser(
        description="Render a .blend scene frame-by-frame with Cycles GPU."
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        required=True,
        help="Directory to write frame_XXXX.png files.",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Optional path to render_config.json.",
    )
    parser.add_argument("--frame-start", type=int, default=None)
    parser.add_argument("--frame-end", type=int, default=None)
    parser.add_argument("--samples", type=int, default=None)
    parser.add_argument("--res-x", type=int, default=None)
    parser.add_argument("--res-y", type=int, default=None)
    parser.add_argument(
        "--device-type",
        type=str,
        default=None,
        choices=["OPTIX", "CUDA", "CPU"],
    )
    parser.add_argument(
        "--no-skip-existing",
        action="store_true",
        help="Re-render frames even if output PNG already exists.",
    )
    return parser.parse_args(argv)


def load_config(config_path: str | None) -> dict[str, Any]:
    """Load render defaults from JSON if provided."""
    defaults: dict[str, Any] = {
        "resolution_x": 1920,
        "resolution_y": 1080,
        "fps": 30,
        "frame_start": 1,
        "frame_end": 150,
        "samples": 128,
        "use_denoising": True,
        "device_type": "OPTIX",
        "output_format": "PNG",
        "skip_existing": True,
    }
    if config_path and Path(config_path).is_file():
        with open(config_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        defaults.update(loaded)
    return defaults


def configure_cycles_device(preferred_type: str) -> str:
    """Enable GPU rendering in Cycles, falling back gracefully if unavailable."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    if preferred_type == "CPU":
        scene.cycles.device = "CPU"
        return "CPU"

    prefs = bpy.context.preferences.addons["cycles"].preferences
    candidates = [preferred_type, "CUDA"] if preferred_type == "OPTIX" else ["CUDA"]

    for backend in candidates:
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            gpu_devices = [d for d in prefs.devices if d.type != "CPU"]
            if gpu_devices:
                for device in prefs.devices:
                    device.use = device.type != "CPU"
                scene.cycles.device = "GPU"
                print(
                    f"[render_scene] Using Cycles backend={backend} "
                    f"with {len(gpu_devices)} GPU(s): "
                    f"{[d.name for d in gpu_devices]}"
                )
                return backend
        except Exception as exc:  # noqa: BLE001
            print(f"[render_scene] Backend {backend} unavailable: {exc}")

    print("[render_scene] No GPU device found. Falling back to CPU.")
    scene.cycles.device = "CPU"
    return "CPU"


def main() -> None:
    """Configure scene settings and render frames sequentially."""
    args = parse_args()
    cfg = load_config(args.config)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    res_x = args.res_x if args.res_x is not None else int(cfg["resolution_x"])
    res_y = args.res_y if args.res_y is not None else int(cfg["resolution_y"])
    frame_start = (
        args.frame_start if args.frame_start is not None else int(cfg["frame_start"])
    )
    frame_end = (
        args.frame_end if args.frame_end is not None else int(cfg["frame_end"])
    )
    samples = args.samples if args.samples is not None else int(cfg["samples"])
    device_type = args.device_type or str(cfg["device_type"])
    skip_existing = False if args.no_skip_existing else bool(cfg["skip_existing"])

    configure_cycles_device(device_type)

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.fps = int(cfg["fps"])
    scene.render.image_settings.file_format = str(cfg["output_format"])

    scene.cycles.samples = samples
    scene.cycles.use_denoising = bool(cfg["use_denoising"])

    # Enable persistent data to speed up static geometry across frames
    scene.render.use_persistent_data = True

    total_frames = frame_end - frame_start + 1
    print(
        f"[render_scene] Rendering frames {frame_start}..{frame_end} "
        f"({total_frames} frames) at {res_x}x{res_y}, {samples} samples -> {output_dir}"
    )

    for frame in range(frame_start, frame_end + 1):
        frame_path = output_dir / f"frame_{frame:04d}.png"
        if skip_existing and frame_path.exists() and frame_path.stat().st_size > 0:
            print(f"[render_scene] Frame {frame:04d} already exists, skipping.")
            continue

        scene.frame_set(frame)
        scene.render.filepath = os.fspath(frame_path)
        bpy.ops.render.render(write_still=True)
        print(f"[render_scene] Completed frame {frame:04d}/{frame_end:04d}")

    print("[render_scene] All requested frames completed.")


if __name__ == "__main__":
    main()
