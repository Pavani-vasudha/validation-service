import json


def validate(json_file_path):

    with open(json_file_path, "r") as file:
        data = json.load(file)

    errors = []

    # Name validation
    if "name" not in data:
        errors.append("Missing field: name")

    # Age validation
    if "age" not in data:
        errors.append("Missing field: age")

    elif not isinstance(data["age"], int):
        errors.append("Age must be integer")

    # Email validation
    if "email" not in data:
        errors.append("Missing field: email")

    elif "@" not in data["email"]:
        errors.append("Invalid email format")

    # Final response
    if len(errors) == 0:

        return {
            "status": "success",
            "message": "Validation Passed"
        }

    else:

        return {
            "status": "failed",
            "errors": errors
        }