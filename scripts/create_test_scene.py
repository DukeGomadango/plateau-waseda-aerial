"""Generate a minimal aerial flyover .blend scene for pipeline verification.

Usage:
    blender -b -P scripts/create_test_scene.py -- --output test_scene.blend
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments passed after '--'."""
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    parser = argparse.ArgumentParser(
        description="Create a lightweight test .blend scene for Colab verification."
    )
    parser.add_argument(
        "--output",
        type=str,
        default="test_scene.blend",
        help="Output .blend file path.",
    )
    parser.add_argument(
        "--frames",
        type=int,
        default=150,
        help="Total animation frames (default: 150 = 5s @ 30fps).",
    )
    return parser.parse_args(argv)


def clear_scene() -> None:
    """Remove all default objects from the Blender scene."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def create_material(name: str, color: tuple[float, float, float, float]) -> bpy.types.Material:
    """Create a simple Principled BSDF material."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = 0.65
    return mat


def build_test_city() -> None:
    """Create a ground plane and simple city block masses."""
    ground_mat = create_material("GroundMat", (0.18, 0.19, 0.20, 1.0))
    building_mat = create_material("BuildingMat", (0.78, 0.76, 0.72, 1.0))
    accent_mat = create_material("LandmarkMat", (0.72, 0.65, 0.52, 1.0))

    bpy.ops.mesh.primitive_plane_add(size=200.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "Ground"
    ground.data.materials.append(ground_mat)

    blocks = [
        (0.0, 0.0, 14.0, 10.0, 24.0, True),
        (-18.0, 12.0, 10.0, 10.0, 16.0, False),
        (20.0, 14.0, 12.0, 8.0, 20.0, False),
        (-16.0, -16.0, 14.0, 12.0, 12.0, False),
        (18.0, -14.0, 10.0, 10.0, 18.0, False),
        (0.0, 24.0, 16.0, 8.0, 14.0, False),
    ]
    for idx, (x, y, sx, sy, sz, is_landmark) in enumerate(blocks):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, sz / 2.0))
        obj = bpy.context.active_object
        obj.name = f"TestBuilding_{idx:02d}"
        obj.scale = (sx, sy, sz)
        obj.data.materials.append(accent_mat if is_landmark else building_mat)


def setup_lighting_and_world() -> None:
    """Add physical sky world shader and directional sunlight."""
    world = bpy.data.worlds.new("AerialSky")
    bpy.context.scene.world = world
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()

    output = tree.nodes.new("ShaderNodeOutputWorld")
    bg = tree.nodes.new("ShaderNodeBackground")
    sky = tree.nodes.new("ShaderNodeTexSky")
    enum_ids = {item.identifier for item in sky.bl_rna.properties["sky_type"].enum_items}
    if "MULTIPLE_SCATTERING" in enum_ids:
        sky.sky_type = "MULTIPLE_SCATTERING"
    elif "NISHITA" in enum_ids:
        sky.sky_type = "NISHITA"
    sky.sun_elevation = math.radians(28.0)
    sky.sun_rotation = math.radians(40.0)
    bg.inputs["Strength"].default_value = 0.8

    tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
    tree.links.new(bg.outputs["Background"], output.inputs["Surface"])


def setup_camera_animation(frames: int) -> None:
    """Create a camera with a smooth drone-style flyover path."""
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 0.0, 8.0))
    target = bpy.context.active_object
    target.name = "CameraTarget"

    bpy.ops.object.camera_add(location=(-45.0, -45.0, 32.0))
    cam = bpy.context.active_object
    cam.name = "AerialCamera"
    cam.data.lens = 35.0
    bpy.context.scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    cam.location = (-45.0, -45.0, 32.0)
    cam.keyframe_insert(data_path="location", frame=1)

    cam.location = (15.0, -35.0, 26.0)
    cam.keyframe_insert(data_path="location", frame=frames // 2)

    cam.location = (42.0, 12.0, 22.0)
    cam.keyframe_insert(data_path="location", frame=frames)

    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = frames


def main() -> None:
    """Build and save the test .blend file."""
    args = parse_args()
    clear_scene()
    build_test_city()
    setup_lighting_and_world()
    setup_camera_animation(args.frames)

    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    print(f"[create_test_scene] Saved test scene to {output_path}")


if __name__ == "__main__":
    main()
