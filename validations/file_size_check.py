import os
import pandas as pd
from pathlib import Path

def check_sizes(folder):

    rows = []

    total = 0

    for root, _, files in os.walk(folder):
        for file in files:

            path = os.path.join(root, file)

            size_kb = round(
                os.path.getsize(path) / 1024, 2
            )

            total += 1

            rows.append({
                "File": file,
                "Size KB": size_kb
            })

    df = pd.DataFrame(rows)
    df.to_csv("file_size_report.csv", index=False)

    print("=== File Size Summary ===")
    print(f"Files scanned : {total}")
    print("CSV saved : file_size_report.csv")


folder_path = Path(
    r"SOURCE_FILE_PATH"
)

check_sizes(folder_path)