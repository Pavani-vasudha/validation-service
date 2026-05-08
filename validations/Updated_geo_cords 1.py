import os
import subprocess
import json
import pandas as pd
from pathlib import Path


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

    df = pd.DataFrame(data)
    df.index += 1
    df.reset_index(inplace=True)
    df.rename(columns={"index": "ID"}, inplace=True)
    return df, total_files, gps_found, total_files - gps_found

# === Run Script ===
# folder_path = os.path.join(os.path.dirname(__file__), "C:\Users\harshtam\Box\Project Pandryn\Client_Other_Categories\Client_Delivery_Other\Pandryn_Oth_6-August-2025_1\AR")
# folder_path = Path(__file__).resolve().parent / "C:\Users\harshtam\Box\Project Pandryn\Client_Other_Categories\Client_Delivery_Other\latest_locale_folder\AR"
# df, total_images, gps_found, missing_count = scan_images_with_exiftool(folder_path)

folder_path = Path(__file__).resolve().parent.parent / "sample_images"

df, total_images, gps_found, missing_count = scan_images_with_exiftool(folder_path)

# Save CSV (blank cells for missing GPS)
output_csv = Path(__file__).resolve().parent.parent / "outputs" / "geo_coords.csv"
df.to_csv(output_csv, index=False)
# df.to_csv("ZH_TW_Part_2_Geo_Cords.csv", index=False)

# Summary
print("\n=== Processing Summary ===")
print(f"Total images scanned : {total_images}")
print(f"Images with GPS data : {gps_found}")
print(f"Images without GPS   : {missing_count}")
# print(f"CSV saved to         : ZH_TW_Part_2_Geo_Cords.csv")
print(f"CSV saved to         : {output_csv}")

