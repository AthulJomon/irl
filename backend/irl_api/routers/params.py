"""Parsing of shared query parameters."""

from ..errors import bad_input


def parse_point(value: str | None, name: str = "near") -> tuple[float, float] | None:
    if value is None or value == "":
        return None
    try:
        lng_s, lat_s = value.split(",")
        lng, lat = float(lng_s), float(lat_s)
    except ValueError as e:
        raise bad_input(f"{name} must be lng,lat") from e
    if not (-180 <= lng <= 180 and -90 <= lat <= 90):
        raise bad_input(f"{name} is outside valid coordinates")
    return lng, lat


def parse_bbox(value: str) -> tuple[float, float, float, float]:
    try:
        parts = [float(p) for p in value.split(",")]
    except ValueError as e:
        raise bad_input("bbox must be minLng,minLat,maxLng,maxLat") from e
    if len(parts) != 4:
        raise bad_input("bbox must be minLng,minLat,maxLng,maxLat")
    min_lng, min_lat, max_lng, max_lat = parts
    if not (-180 <= min_lng < max_lng <= 180 and -90 <= min_lat < max_lat <= 90):
        raise bad_input("bbox corners are out of order or outside valid coordinates")
    return min_lng, min_lat, max_lng, max_lat
