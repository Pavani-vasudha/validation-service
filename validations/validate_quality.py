import json

def validate(json_path):

    with open(json_path, 'r') as f:
        data = json.load(f)

    score = 100
    warnings = []

    if len(data.get("name", "")) < 3:
        score -= 20
        warnings.append("Name too short")

    return {
        "status": "success",
        "quality_score": score,
        "warnings": warnings
    }