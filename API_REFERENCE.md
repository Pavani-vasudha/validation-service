# Validation Service API Reference

## Quick Start

Base URL: `http://localhost:5000`

### Run a Validation
```bash
curl -X POST http://localhost:5000/api/validate \
  -H "Content-Type: application/json" \
  -d '{
    "script": "Updated_geo_cords 1.py",
    "output": "/path/to/images",
    "output_path": "results"
  }'
```

### Get Validation History
```bash
curl http://localhost:5000/api/validations?page=1&per_page=20
```

### Get Validation Details
```bash
curl http://localhost:5000/api/validations/42
```

---

## API Endpoints

### 1. POST /api/validate
**Run a validation script**

**Request:**
```json
{
  "script": "string (required)",
  "output": "string (required)",
  "output_path": "string (optional)"
}
```

**Response (Success):**
```json
{
  "status": "success",
  "run_id": 42,
  "message": "Validation executed successfully",
  "data": {
    "source_path": "/path/to/input",
    "output_dir": "/path/to/output",
    "validation_output": "Script output text...",
    "output_files": [
      {
        "filename": "result.csv",
        "path": "/path/to/result.csv",
        "source": "root"
      }
    ],
    "files_count": 1
  }
}
```

**Validation Errors** (request rejected before the script runs — no `run_id`):

Missing mandatory field — **HTTP 400**:
```json
{
  "status": "error",
  "message": "Missing required field(s): script_path, source_file_path",
  "error": "These mandatory fields are required: script_path, source_file_path"
}
```

Validation script not found — **HTTP 404**:
```json
{
  "status": "error",
  "message": "Validation script not found",
  "error": "Script 'invalid_script.py' does not exist in 'validations'"
}
```

Source path not found — **HTTP 404**:
```json
{
  "status": "error",
  "message": "Source path not found",
  "error": "Source file or folder does not exist: /path/to/missing.json"
}
```

**Response (Script Runtime Error)** — validation passed but the script raised an exception (recorded with a `run_id`), **HTTP 400**:
```json
{
  "status": "error",
  "run_id": 43,
  "message": "Validation failed",
  "error": "Error message",
  "details": "Full traceback..."
}
```

---

### 2. GET /api/validations
**Get paginated validation history**

**Query Parameters:**
- `page` (optional, default=1): Page number
- `per_page` (optional, default=20): Items per page

**Response:**
```json
{
  "status": "success",
  "data": {
    "total": 150,
    "pages": 8,
    "current_page": 1,
    "per_page": 20,
    "validations": [
      {
        "id": 42,
        "script": "Updated_geo_cords 1.py",
        "output": "/path/to/images",
        "success": true,
        "validation_output": "Output...",
        "error_message": null,
        "files_count": 1,
        "created_at": "2026-06-04 10:30:45",
        "output_files": [
          {
            "filename": "geo_coords.csv",
            "path": "/path/to/output.csv",
            "created_at": "2026-06-04 10:30:45"
          }
        ]
      }
    ]
  }
}
```

---

### 3. GET /api/validations/:id
**Get specific validation details**

**Path Parameters:**
- `id` (required): Validation run ID

**Response:**
```json
{
  "status": "success",
  "data": {
    "id": 42,
    "script": "Updated_geo_cords 1.py",
    "output": "/path/to/images",
    "success": true,
    "validation_output": "Output...",
    "error_message": null,
    "files_count": 1,
    "created_at": "2026-06-04 10:30:45",
    "output_files": [
      {
        "filename": "geo_coords.csv",
        "path": "/path/to/output.csv",
        "created_at": "2026-06-04 10:30:45"
      }
    ]
  }
}
```

---

## Examples

### Python
```python
import requests

# Run validation
response = requests.post(
    'http://localhost:5000/api/validate',
    json={
        'script': 'Updated_geo_cords 1.py',
        'output': '/path/to/images',
        'output_path': 'results'
    }
)

result = response.json()
if result['status'] == 'success':
    print(f"Run ID: {result['run_id']}")
    print(f"Files: {result['data']['files_count']}")
else:
    print(f"Error: {result['error']}")

# Get history
history = requests.get('http://localhost:5000/api/validations?page=1')
print(history.json())

# Get details
details = requests.get('http://localhost:5000/api/validations/42')
print(details.json())
```

### JavaScript
```javascript
// Run validation
fetch('/api/validate', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    script: 'Updated_geo_cords 1.py',
    output: '/path/to/images',
    output_path: 'results'
  })
})
.then(r => r.json())
.then(data => console.log(data));

// Get history
fetch('/api/validations?page=1')
  .then(r => r.json())
  .then(data => console.log(data));

// Get details
fetch('/api/validations/42')
  .then(r => r.json())
  .then(data => console.log(data));
```

---

## Status Codes

- **200** - Success (check `status` field in response)
- **400** - Missing mandatory field, or the script raised an error during execution
- **404** - Validation script/source path not found, or `/api/validations/:id` ID doesn't exist

---

## Response Format

All API responses follow this structure:

**Success:**
```json
{
  "status": "success",
  "data": { ... }
}
```

**Error:**
```json
{
  "status": "error",
  "error": "Error message",
  "details": "Optional detailed traceback"
}
```

---

## Output Path Examples

When calling `/api/validate`, the `output_path` parameter can be:

1. **Filename only**: Saves to `outputs/filename.csv`
   ```json
   { "output_path": "results.csv" }
   ```

2. **Relative path**: Saves to `outputs/subdir/filename.csv`
   ```json
   { "output_path": "results/geo_data.csv" }
   ```

3. **Absolute path**: Saves to exact location
   ```json
   { "output_path": "/absolute/path/to/results.csv" }
   ```

4. **Empty/omitted**: Uses default outputs folder
   ```json
   { "output_path": "" }
   ```

---

## Database

All validation runs are stored in SQLite database (`validation_runs.db`):
- Automatically created on first run
- Stores script name, input path, output, and generated files
- Supports pagination and full history retrieval

---

## Integration

### Browser UI
Access the validation service at: `http://localhost:5000`

### API Documentation
View full docs at: `http://localhost:5000/api-docs`

### Legacy Endpoints (for backward compatibility)
- `POST /run-validation` - Form wrapper around `/api/validate`
- `GET /validation-history` - Returns JSON for history page
- `GET /validation-run/:id` - Get validation details

---

## Notes

- All timestamps are in UTC and formatted as `YYYY-MM-DD HH:MM:SS`
- File paths are absolute system paths
- Output files are tracked and linked to validation runs
- Request content-type can be `application/json` or `application/x-www-form-urlencoded`
