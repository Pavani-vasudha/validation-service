# Output Path Integration Guide

## Overview

The validation service now supports saving output files to user-specified directories. To enable this for your validation scripts, use the following placeholders:

## Available Placeholders

### 1. `OUTPUT_DIR_PATH`
The directory where output files should be saved. Replace this placeholder with your directory path logic.

### 2. `OUTPUT_FILENAME` (Optional)
The filename specified by the user (if provided).

## How to Update Your Scripts

### Example 1: Simple CSV Export

**Before:**
```python
import pandas as pd

# Your processing code here
df = pd.DataFrame(data)

# Save to current directory
df.to_csv("output.csv", index=False)
```

**After:**
```python
import pandas as pd
import os

# Your processing code here
df = pd.DataFrame(data)

# Use OUTPUT_DIR_PATH placeholder
try:
    output_file_path = os.path.join(OUTPUT_DIR_PATH, "output.csv")
except:
    output_file_path = "output.csv"  # Fallback

df.to_csv(output_file_path, index=False)
print(f"File saved to: {output_file_path}")
```

### Example 2: Using Custom Filename

**Before:**
```python
df.to_csv("results.csv", index=False)
```

**After:**
```python
try:
    # Use custom filename if provided by user
    filename = OUTPUT_FILENAME if OUTPUT_FILENAME else "results.csv"
    output_file_path = os.path.join(OUTPUT_DIR_PATH, filename)
except:
    output_file_path = "results.csv"  # Fallback

df.to_csv(output_file_path, index=False)
```

### Example 3: Multiple Output Files

```python
import os

try:
    output_dir = OUTPUT_DIR_PATH
except:
    output_dir = "."

# Create subdirectories if needed
os.makedirs(output_dir, exist_ok=True)

# Save multiple files
df1.to_csv(os.path.join(output_dir, "data1.csv"), index=False)
df2.to_csv(os.path.join(output_dir, "data2.csv"), index=False)
```

## Usage in Web Form

1. User selects script and input file
2. User (optionally) enters output path, e.g.:
   - `results.csv` → saves to `outputs/results.csv`
   - `geo_results/output.csv` → saves to `outputs/geo_results/output.csv`
   - `C:\Users\...\results.csv` → saves to absolute path
3. System automatically replaces `OUTPUT_DIR_PATH` placeholder
4. Script saves files to that location
5. Files are tracked and displayed in results

## Best Practices

1. **Always use try/except** for placeholders to ensure backward compatibility
2. **Use `os.path.join()`** to build paths (works on all OS)
3. **Use `os.makedirs(exist_ok=True)`** before saving
4. **Print the final path** so users know where files were saved
5. **Handle both absolute and relative paths** in your fallback

## Key Changes in Backend

- Scripts receive `OUTPUT_DIR_PATH` as a placeholder
- Output directory is created automatically
- All files are tracked before/after execution
- New files are copied to the output directory
- File paths are stored in database for history
