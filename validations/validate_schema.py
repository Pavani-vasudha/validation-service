import json

def validate(json_path):

    with open(json_path, 'r') as f:
        data = json.load(f)

    errors = []

    required_fields = ["id", "name", "email"]

    for field in required_fields:
        if field not in data:
            errors.append(f"{field} is missing")

    if errors:
        return {
            "status": "failed",
            "errors": errors
        }

    return {
        "status": "success",
        "message": "Validation Passed"
    }