"""Fetch and stitch Geospatial Information Authority of Japan (GSI) orthophoto tiles.

Tiles source: https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{z}/{x}/{y}.jpg
(GSI Tiles - please follow GSI's terms of use and attribution guidelines.)

Usage:
    python scripts/fetch_gsi_ortho.py --lat 35.7090 --lon 139.7195 --zoom 17 --radius 5
"""

from __future__ import annotations

import argparse
import json
import math
import urllib.request
from pathlib import Path

from PIL import Image


def latlon_to_tile(lat: float, lon: float, zoom: int) -> tuple[int, int]:
    """Convert WGS84 lat/lon to XYZ Slippy Map tile indices."""
    lat_rad = math.radians(lat)
    n = 2**zoom
    xtile = int((lon + 180.0) / 360.0 * n)
    ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return xtile, ytile


def tile_to_latlon(xtile: float, ytile: float, zoom: int) -> tuple[float, float]:
    """Convert fractional XYZ tile coordinates to WGS84 lat/lon (NW corner)."""
    n = 2**zoom
    lon_deg = xtile / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * ytile / n)))
    lat_deg = math.degrees(lat_rad)
    return lat_deg, lon_deg


def fetch_and_stitch(
    lat: float,
    lon: float,
    zoom: int,
    radius: int,
    out_image: Path,
    out_meta: Path,
) -> None:
    """Download a (2*radius+1)^2 grid of GSI tiles and stitch into one JPEG."""
    cx, cy = latlon_to_tile(lat, lon, zoom)
    grid_size = 2 * radius + 1
    tile_px = 256
    canvas = Image.new("RGB", (grid_size * tile_px, grid_size * tile_px))

    headers = {"User-Agent": "plateau-waseda-aerial/1.0"}
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            tx = cx + dx
            ty = cy + dy
            url = f"https://cyberjapandata.gsi.go.jp/xyz/seamlessphoto/{zoom}/{tx}/{ty}.jpg"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                tile_img = Image.open(resp).convert("RGB")
            px = (dx + radius) * tile_px
            py = (dy + radius) * tile_px
            canvas.paste(tile_img, (px, py))

    out_image.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_image, quality=92)

    lat_north, lon_west = tile_to_latlon(cx - radius, cy - radius, zoom)
    lat_south, lon_east = tile_to_latlon(cx + radius + 1, cy + radius + 1, zoom)

    meta = {
        "source": "GSI seamlessphoto",
        "zoom": zoom,
        "center_lat": lat,
        "center_lon": lon,
        "lat_north": lat_north,
        "lat_south": lat_south,
        "lon_west": lon_west,
        "lon_east": lon_east,
        "width_px": canvas.width,
        "height_px": canvas.height,
    }
    with open(out_meta, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(
        f"[fetch_gsi_ortho] Saved {canvas.width}x{canvas.height} ortho to {out_image} "
        f"(N={lat_north:.6f}, S={lat_south:.6f}, W={lon_west:.6f}, E={lon_east:.6f})"
    )


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Fetch GSI aerial orthophoto tiles.")
    parser.add_argument("--lat", type=float, default=35.7090)
    parser.add_argument("--lon", type=float, default=139.7195)
    parser.add_argument("--zoom", type=int, default=17)
    parser.add_argument("--radius", type=int, default=5)
    parser.add_argument("--out-image", type=str, default="data/waseda_ortho.jpg")
    parser.add_argument("--out-meta", type=str, default="data/waseda_ortho_meta.json")
    args = parser.parse_args()

    fetch_and_stitch(
        lat=args.lat,
        lon=args.lon,
        zoom=args.zoom,
        radius=args.radius,
        out_image=Path(args.out_image),
        out_meta=Path(args.out_meta),
    )


if __name__ == "__main__":
    main()
