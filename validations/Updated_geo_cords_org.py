import os
import subprocess
import json
from pathlib import Path

try:
    import pandas as pd
except ImportError:
    pd = None

# Allowed image formats
IMAGE_EXTENSIONS = {".jpeg", ".jpg", ".png", ".dng", ".heic", ".heif", ".tiff", ".bmp"}

def dms_to_dd(value, ref=None):
    """Convert GPS coordinates from EXIF data to decimal degrees."""
    if not value:
        return None
    if isinstance(value, (float, int)):
        return float(value)
    if isinstance(value, list) and len(value) == 3:
        try:
            dd = float(value[0]) + float(value[1]) / 60 + float(value[2]) / 3600
            if ref in ["S", "W"]:
                dd *= -1
            return dd
        except (ValueError, TypeError):
            return None
    if isinstance(value, str):
        parts = value.strip().split()
        try:
            degrees = float(parts[0])
            minutes = float(parts[2].replace("'", ""))
            seconds = float(parts[3].replace('"', ""))
            direction = parts[4] if len(parts) >= 5 else ref
            dd = degrees + (minutes / 60) + (seconds / 3600)
            if direction in ["S", "W"]:
                dd *= -1
            return dd
        except (IndexError, ValueError):
            return None
    return None

def extract_gps_with_exiftool(image_path):
    """Extract GPS metadata using ExifTool."""
    try:
        result = subprocess.run(
            ["exiftool", "-GPSLatitude", "-GPSLatitudeRef", "-GPSLongitude", "-GPSLongitudeRef", "-j", image_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        metadata = json.loads(result.stdout)
        if not metadata or not isinstance(metadata, list) or len(metadata) == 0:
            return None
        meta = metadata[0]
        if "GPSLatitude" in meta and "GPSLongitude" in meta:
            lat = dms_to_dd(meta["GPSLatitude"], meta.get("GPSLatitudeRef"))
            lon = dms_to_dd(meta["GPSLongitude"], meta.get("GPSLongitudeRef"))
            return {"Latitude": lat, "Longitude": lon}
        return None
    except Exception as e:
        print(f"Error reading {image_path}: {e}")
        return None




def scan_images_with_exiftool(root_dir):
    """Traverse folder for allowed extensions, extract GPS data."""
    data = []
    total_files = 0
    gps_found = 0

    for root, _, files in os.walk(root_dir):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext in IMAGE_EXTENSIONS:
                total_files += 1
                image_path = os.path.join(root, file)
                print(f"Processing [{total_files}]: {image_path}")
                gps_data = extract_gps_with_exiftool(image_path)
                if gps_data:
                    gps_found += 1
                    lat, lon = gps_data["Latitude"], gps_data["Longitude"]
                else:
                    lat, lon = None, None
                # Add a row for every image (GPS or not)
                data.append({
                    "Image Path": image_path,
                    "Latitude": lat,
                    "Longitude": lon
                })

    if pd is not None:
        df = pd.DataFrame(data)
        df.index += 1
        df.reset_index(inplace=True)
        df.rename(columns={"index": "ID"}, inplace=True)
        return df, total_files, gps_found, total_files - gps_found

    for idx, row in enumerate(data, start=1):
        row["ID"] = idx

    return data, total_files, gps_found, total_files - gps_found

# === Run Script ===
# Old top-level invocation removed so the file can be safely imported by the Flask app.
# This module now exposes validate() and run_scan() for the UI.

import csv

def write_csv(df, output_path):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if pd is not None and hasattr(df, "to_csv"):
        df.to_csv(output_path, index=False)
        return output_path

    fieldnames = ["ID", "Image Path", "Latitude", "Longitude"]
    with output_path.open("w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(df)

    return output_path


def run_scan(output_path=None):
    folder_path = Path(__file__).resolve().parent.parent / "sample_images"
    df, total_images, gps_found, missing_count = scan_images_with_exiftool(folder_path)

    if output_path is None:
        output_path = Path(__file__).resolve().parent.parent / "outputs" / "geo_coords.csv"

    output_path = write_csv(df, output_path)

    return {
        "status": "success",
        "total_images_scanned": total_images,
        "gps_found": gps_found,
        "missing_count": missing_count,
        "csv_saved_to": str(output_path)
    }


def validate(output_path=None):
    return run_scan(output_path)


if __name__ == "__main__":
    main_output = Path(__file__).resolve().parent.parent / "outputs" / "ZH_TW_Part_2_Geo_Cords.csv"
    result = run_scan(main_output)
    print(json.dumps(result, indent=2))

