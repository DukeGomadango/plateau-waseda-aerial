"""Build a Waseda-area PLATEAU aerial scene (.blend) with GSI orthophoto & realistic lighting.

Usage:
    blender -b -P scripts/build_waseda_scene.py -- \
        --gml-dir data/waseda_citygml \
        --addon-dir data/addons/Plateau-Blender-Importer-main \
        --ortho-image data/waseda_ortho.jpg \
        --ortho-meta data/waseda_ortho_meta.json \
        --output data/waseda_aerial.blend
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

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
        description="Import Waseda PLATEAU CityGML + GSI ortho into a packed .blend scene."
    )
    parser.add_argument("--gml-dir", type=str, default="data/waseda_citygml")
    parser.add_argument(
        "--addon-dir",
        type=str,
        default="data/addons/Plateau-Blender-Importer-main",
    )
    parser.add_argument("--ortho-image", type=str, default="data/waseda_ortho.jpg")
    parser.add_argument("--ortho-meta", type=str, default="data/waseda_ortho_meta.json")
    parser.add_argument("--output", type=str, default="data/waseda_aerial.blend")
    parser.add_argument(
        "--meshes",
        type=str,
        default="53394556,53394546,53394566,53394545,53394557",
    )
    parser.add_argument("--origin-lat", type=float, default=35.7095)
    parser.add_argument("--origin-lon", type=float, default=139.7055)
    parser.add_argument("--frames", type=int, default=150)
    parser.add_argument(
        "--no-tran",
        action="store_true",
        help="Skip flat road (tran) meshes so GSI orthophoto ground is fully visible.",
    )
    parser.add_argument(
        "--cam-elev-offset",
        type=float,
        default=0.0,
        help="Extra height offset (m) added to camera & target for tall skyscraper areas.",
    )
    return parser.parse_args(argv)


def clear_scene() -> None:
    """Remove all default objects from the Blender scene."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def get_bsdf_node(nodes: bpy.types.bpy_prop_collection) -> bpy.types.Node | None:
    """Find the Principled BSDF node regardless of Blender UI locale."""
    return next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)


def make_principled_material(
    name: str,
    base_color: tuple[float, float, float, float],
    roughness: float,
    ior: float | None = None,
) -> bpy.types.Material:
    """Create a Principled BSDF material with given base color and roughness."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = get_bsdf_node(mat.node_tree.nodes)
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Roughness"].default_value = roughness
        if ior is not None and "IOR" in bsdf.inputs:
            bsdf.inputs["IOR"].default_value = ior
    return mat


def import_plateau_meshes(
    gml_dir: Path,
    addon_dir: Path,
    mesh_codes: list[str],
    origin_lat: float,
    origin_lon: float,
    skip_tran: bool = False,
) -> tuple[int, Any, float]:
    """Import CityGML meshes and apply category-based materials."""
    addon_parent = str(addon_dir.parent.resolve())
    if addon_parent not in sys.path:
        sys.path.insert(0, addon_parent)

    pkg_name = addon_dir.name
    load_gml_mod = __import__(f"{pkg_name}.LoadGML", fromlist=["LoadGML"])
    set_mesh_mod = __import__(f"{pkg_name}.SetMesh", fromlist=["SetMesh"])

    loader = load_gml_mod.LoadGML()
    setmesh = set_mesh_mod.SetMesh()

    road_mat = make_principled_material("AsphaltRoadMat", (0.045, 0.048, 0.052, 1.0), 0.78)
    bridge_mat = make_principled_material("BridgeMat", (0.32, 0.32, 0.31, 1.0), 0.75)
    water_mat = make_principled_material("WaterMat", (0.03, 0.07, 0.10, 1.0), 0.12, ior=1.333)
    concrete_mat = make_principled_material("ConcreteBldgMat", (0.56, 0.54, 0.51, 1.0), 0.74)

    category_mats = {
        "tran": road_mat,
        "brid": bridge_mat,
        "wtr": water_mat,
    }

    categories = ["bldg", "brid", "wtr"] if skip_tran else ["bldg", "tran", "brid", "wtr"]
    imported_count = 0
    road_z_samples: list[float] = []
    bldg_z_samples: list[float] = []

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
                before_objs = set(bpy.data.objects.keys())
                setmesh.mesh(
                    bpy.context,
                    poly,
                    str(cat_dir),
                    gml_file.name,
                    True,
                    "PrincipledBSDF",
                )
                new_objs = [
                    bpy.data.objects[name]
                    for name in bpy.data.objects.keys()
                    if name not in before_objs
                ]

                override_mat = category_mats.get(cat)
                for obj in new_objs:
                    if obj.type != "MESH":
                        continue
                    if override_mat is not None:
                        obj.data.materials.clear()
                        obj.data.materials.append(override_mat)
                    elif cat == "bldg":
                        # Replace untextured white "Default" materials with warm architectural concrete
                        for idx, mat in enumerate(obj.data.materials):
                            if mat is not None and mat.name.startswith("Default"):
                                obj.data.materials[idx] = concrete_mat

                    if cat == "tran" and len(obj.data.vertices) > 0:
                        road_z_samples.append(obj.data.vertices[0].co.z)
                    elif cat == "bldg" and len(obj.data.vertices) > 0:
                        bldg_z_samples.append(min(v.co.z for v in obj.data.vertices))

                imported_count += 1

    if road_z_samples:
        ground_z = float(np.percentile(road_z_samples, 10))
    elif bldg_z_samples:
        ground_z = float(np.percentile(bldg_z_samples, 15))
    else:
        ground_z = 0.0
    print(f"[build_waseda_scene] Estimated ground_z = {ground_z:.2f}m")
    return imported_count, load_gml_mod.DistanceCalc(), ground_z


def add_gsi_ortho_ground(
    ortho_image: Path,
    ortho_meta: Path,
    origin_lat: float,
    origin_lon: float,
    ground_z: float,
    dc: Any,
) -> None:
    """Create a georeferenced ground plane textured with GSI aerial imagery."""
    if ortho_image.is_file() and ortho_meta.is_file():
        with open(ortho_meta, "r", encoding="utf-8") as f:
            meta = json.load(f)

        x_west, y_north = dc.calc(meta["lat_north"], meta["lon_west"], origin_lat, origin_lon)
        x_east, y_south = dc.calc(meta["lat_south"], meta["lon_east"], origin_lat, origin_lon)
        z = ground_z - 0.05

        mesh = bpy.data.meshes.new("GSIOrthoGroundMesh")
        verts = [
            (x_west, y_south, z),
            (x_east, y_south, z),
            (x_east, y_north, z),
            (x_west, y_north, z),
        ]
        mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
        uv_layer = mesh.uv_layers.new(name="UVMap")
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        for loop_idx, uv in enumerate(uvs):
            uv_layer.data[loop_idx].uv = uv
        mesh.update()

        ground_obj = bpy.data.objects.new("GSIOrthoGround", mesh)
        bpy.context.scene.collection.objects.link(ground_obj)

        mat = bpy.data.materials.new(name="GSIOrthoMat")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = get_bsdf_node(nodes)
        tex = nodes.new(type="ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(ortho_image.resolve()))
        tex.extension = "EXTEND"
        if bsdf is not None:
            bsdf.inputs["Roughness"].default_value = 0.92
            links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        ground_obj.data.materials.append(mat)
        print(
            f"[build_waseda_scene] Placed GSI ortho ground at z={z:.2f}m "
            f"(X: {x_west:.1f}..{x_east:.1f}, Y: {y_south:.1f}..{y_north:.1f})"
        )
    else:
        bpy.ops.mesh.primitive_plane_add(size=4000.0, location=(0.0, 0.0, ground_z - 0.5))
        ground = bpy.context.active_object
        ground.name = "BaseGround"
        ground.data.materials.append(
            make_principled_material("BaseGroundMat", (0.12, 0.13, 0.14, 1.0), 0.85)
        )


def setup_world_sky_and_exposure() -> None:
    """Configure golden-hour physical sky and AgX exposure to prevent blowouts."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("WasedaAerialSky")
    scene.world = world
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

    sky.sun_elevation = math.radians(16.0)
    sky.sun_rotation = math.radians(52.0)
    bg.inputs["Strength"].default_value = 0.22

    tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
    tree.links.new(bg.outputs["Background"], output.inputs["Surface"])

    # Color management: AgX + controlled exposure
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:  # noqa: BLE001
        pass
    scene.view_settings.exposure = -1.8


def setup_aerial_camera(
    frames: int, ground_z: float, elev_offset: float = 0.0
) -> None:
    """Set up a smooth drone-style flyover camera over the target area."""
    bpy.ops.object.empty_add(
        type="PLAIN_AXES", location=(0.0, -20.0, ground_z + 25.0 + elev_offset * 0.4)
    )
    target = bpy.context.active_object
    target.name = "WasedaTarget"

    bpy.ops.object.camera_add(
        location=(-340.0, 160.0, ground_z + 185.0 + elev_offset)
    )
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

    cam.location = (-340.0, 160.0, ground_z + 185.0 + elev_offset)
    cam.keyframe_insert(data_path="location", frame=1)

    cam.location = (-80.0, 180.0, ground_z + 150.0 + elev_offset)
    cam.keyframe_insert(data_path="location", frame=frames // 2)

    cam.location = (180.0, 120.0, ground_z + 135.0 + elev_offset)
    cam.keyframe_insert(data_path="location", frame=frames)

    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = frames


def main() -> None:
    """Import Waseda CityGML + GSI ortho, configure scene, pack textures, and save."""
    args = parse_args()
    gml_dir = Path(args.gml_dir).resolve()
    addon_dir = Path(args.addon_dir).resolve()
    ortho_image = Path(args.ortho_image).resolve()
    ortho_meta = Path(args.ortho_meta).resolve()
    output_path = Path(args.output).resolve()
    mesh_codes = [m.strip() for m in args.meshes.split(",") if m.strip()]

    clear_scene()
    count, dc, ground_z = import_plateau_meshes(
        gml_dir=gml_dir,
        addon_dir=addon_dir,
        mesh_codes=mesh_codes,
        origin_lat=args.origin_lat,
        origin_lon=args.origin_lon,
        skip_tran=args.no_tran,
    )
    print(f"[build_waseda_scene] Imported {count} CityGML file(s).")

    add_gsi_ortho_ground(
        ortho_image=ortho_image,
        ortho_meta=ortho_meta,
        origin_lat=args.origin_lat,
        origin_lon=args.origin_lon,
        ground_z=ground_z,
        dc=dc,
    )
    setup_world_sky_and_exposure()
    setup_aerial_camera(args.frames, ground_z, args.cam_elev_offset)

    bpy.ops.file.pack_all()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
    print(f"[build_waseda_scene] Saved packed scene to {output_path}")


if __name__ == "__main__":
    main()
