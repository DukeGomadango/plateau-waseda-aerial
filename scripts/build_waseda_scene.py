"""Build a Waseda-area PLATEAU aerial scene (.blend) using Plateau-Blender-Importer.

Usage:
    blender -b -P scripts/build_waseda_scene.py -- \
        --gml-dir data/waseda_citygml \
        --addon-dir data/addons/Plateau-Blender-Importer-main \
        --output data/waseda_aerial.blend
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
import numpy as np

# Compatibility shim for Blender 5.x (NumPy 2.0+) with Plateau-Blender-Importer
if not hasattr(np, "asfarray"):
    np.asfarray = lambda arr, dtype=np.float64: np.asarray(arr, dtype=dtype)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments passed after '--'."""
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    parser = argparse.ArgumentParser(
        description="Import Waseda PLATEAU CityGML into a packed .blend aerial scene."
    )
    parser.add_argument(
        "--gml-dir",
        type=str,
        default="data/waseda_citygml",
        help="Root directory of extracted PLATEAU CityGML data.",
    )
    parser.add_argument(
        "--addon-dir",
        type=str,
        default="data/addons/Plateau-Blender-Importer-main",
        help="Extracted Plateau-Blender-Importer directory.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/waseda_aerial.blend",
        help="Output .blend file path.",
    )
    parser.add_argument(
        "--meshes",
        type=str,
        default="53394557,53394556,53394546,53394547,53394558",
        help="Comma-separated 3rd-level mesh codes to import.",
    )
    parser.add_argument(
        "--origin-lat",
        type=float,
        default=35.7090,
        help="Origin latitude (default: Waseda University Okuma Auditorium).",
    )
    parser.add_argument(
        "--origin-lon",
        type=float,
        default=139.7195,
        help="Origin longitude (default: Waseda University Okuma Auditorium).",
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


def import_plateau_meshes(
    gml_dir: Path,
    addon_dir: Path,
    mesh_codes: list[str],
    origin_lat: float,
    origin_lon: float,
) -> int:
    """Import CityGML building, road, bridge, and water meshes."""
    addon_parent = str(addon_dir.parent.resolve())
    if addon_parent not in sys.path:
        sys.path.insert(0, addon_parent)

    pkg_name = addon_dir.name
    load_gml_mod = __import__(f"{pkg_name}.LoadGML", fromlist=["LoadGML"])
    set_mesh_mod = __import__(f"{pkg_name}.SetMesh", fromlist=["SetMesh"])

    loader = load_gml_mod.LoadGML()
    setmesh = set_mesh_mod.SetMesh()

    categories = ["bldg", "tran", "brid", "wtr"]
    imported_count = 0

    for cat in categories:
        cat_dir = gml_dir / "udx" / cat
        if not cat_dir.is_dir():
            continue
        for mesh in mesh_codes:
            for gml_file in sorted(cat_dir.glob(f"{mesh}_*.gml")):
                print(f"[build_waseda_scene] Loading {cat}/{gml_file.name}...")
                result = loader.load(str(gml_file))
                poly = loader.positionSet(
                    result,
                    origin_lat,
                    origin_lon,
                    0,
                    1.0,
                    -500.0,
                    False,
                )
                setmesh.mesh(
                    bpy.context,
                    poly,
                    str(cat_dir),
                    gml_file.name,
                    True,
                    "PrincipledBSDF",
                )
                imported_count += 1

    return imported_count


def add_ground_plane() -> None:
    """Add a large subtle dark-neutral base ground plane beneath the city."""
    bpy.ops.mesh.primitive_plane_add(size=4000.0, location=(0.0, 0.0, -0.5))
    ground = bpy.context.active_object
    ground.name = "BaseGround"
    mat = bpy.data.materials.new(name="BaseGroundMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.12, 0.13, 0.14, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85
    ground.data.materials.append(mat)


def setup_world_sky() -> None:
    """Configure a photorealistic physical sky world shader."""
    world = bpy.data.worlds.new("WasedaAerialSky")
    bpy.context.scene.world = world
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()

    output = tree.nodes.new("ShaderNodeOutputWorld")
    bg = tree.nodes.new("ShaderNodeBackground")
    sky = tree.nodes.new("ShaderNodeTexSky")
    enum_ids = {
        item.identifier for item in sky.bl_rna.properties["sky_type"].enum_items
    }
    if "MULTIPLE_SCATTERING" in enum_ids:
        sky.sky_type = "MULTIPLE_SCATTERING"
    elif "NISHITA" in enum_ids:
        sky.sky_type = "NISHITA"

    sky.sun_elevation = math.radians(24.0)
    sky.sun_rotation = math.radians(45.0)
    bg.inputs["Strength"].default_value = 0.85

    tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
    tree.links.new(bg.outputs["Background"], output.inputs["Surface"])


def setup_aerial_camera(frames: int) -> None:
    """Set up a smooth drone-style flyover camera focused on Waseda campus."""
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 0.0, 15.0))
    target = bpy.context.active_object
    target.name = "WasedaTarget"

    bpy.ops.object.camera_add(location=(-220.0, -240.0, 140.0))
    cam = bpy.context.active_object
    cam.name = "AerialCamera"
    cam.data.lens = 35.0
    cam.data.clip_start = 0.5
    cam.data.clip_end = 10000.0
    bpy.context.scene.camera = cam

    track = cam.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    cam.location = (-220.0, -240.0, 140.0)
    cam.keyframe_insert(data_path="location", frame=1)

    cam.location = (40.0, -180.0, 110.0)
    cam.keyframe_insert(data_path="location", frame=frames // 2)

    cam.location = (200.0, 60.0, 95.0)
    cam.keyframe_insert(data_path="location", frame=frames)

    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = frames


def main() -> None:
    """Import Waseda CityGML, configure scene, pack textures, and save .blend."""
    args = parse_args()
    gml_dir = Path(args.gml_dir).resolve()
    addon_dir = Path(args.addon_dir).resolve()
    output_path = Path(args.output).resolve()
    mesh_codes = [m.strip() for m in args.meshes.split(",") if m.strip()]

    clear_scene()
    count = import_plateau_meshes(
        gml_dir=gml_dir,
        addon_dir=addon_dir,
        mesh_codes=mesh_codes,
        origin_lat=args.origin_lat,
        origin_lon=args.origin_lon,
    )
    print(f"[build_waseda_scene] Imported {count} CityGML file(s).")

    add_ground_plane()
    setup_world_sky()
    setup_aerial_camera(args.frames)

    # Pack all external CityGML textures so the .blend is portable to Colab
    bpy.ops.file.pack_all()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    print(f"[build_waseda_scene] Saved packed scene to {output_path}")


if __name__ == "__main__":
    main()
