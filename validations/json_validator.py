import os
import json
import pandas as pd
from pathlib import Path

REQUIRED_KEYS = ["id", "name", "email"]

def validate(folder):

    rows = []

    total = 0

    for root, _, files in os.walk(folder):
        for file in files:

            if file.endswith(".json"):

                total += 1

                path = os.path.join(root, file)

                try:
                    with open(path, "r") as f:
                        data = json.load(f)

                    missing = []

                    for key in REQUIRED_KEYS:
                        if key not in data:
                            missing.append(key)

                    status = "PASS" if not missing else "FAIL"

                    rows.append({
                        "File": file,
                        "Status": status,
                        "Missing Keys": ",".join(missing)
                    })

                except Exception as e:
                    rows.append({
                        "File": file,
                        "Status": "ERROR",
                        "Missing Keys": str(e)
                    })

    df = pd.DataFrame(rows)
    df.to_csv("json_validation_report.csv", index=False)

    print("=== JSON Validation Summary ===")
    print(f"Files scanned : {total}")
    print("CSV saved : json_validation_report.csv")


folder_path = Path(
    r"SOURCE_FILE_PATH"
)

validate(folder_path)