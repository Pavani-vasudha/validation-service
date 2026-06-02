import os
import pandas as pd
from pathlib import Path

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}

def scan_folder(folder):
    rows = []

    count = 0

    for root, _, files in os.walk(folder):
        for file in files:
            ext = os.path.splitext(file)[1].lower()

            if ext in IMAGE_EXTENSIONS:
                count += 1

                rows.append({
                    "File Name": file,
                    "Extension": ext
                })

    df = pd.DataFrame(rows)
    df.to_csv("image_count_report.csv", index=False)

    print("=== Image Count Summary ===")
    print(f"Total Images : {count}")
    print("CSV saved : image_count_report.csv")


folder_path = Path(
    r"SOURCE_FILE_PATH"
)

scan_folder(folder_path)