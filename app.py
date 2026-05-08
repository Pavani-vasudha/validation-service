from flask import Flask, render_template, request, jsonify
import inspect
import os
import importlib.util

app = Flask(__name__)

VALIDATION_FOLDER = "validations"
OUTPUT_FOLDER = "outputs"


@app.route("/")
def index():

    scripts = [
        f for f in os.listdir(VALIDATION_FOLDER)
        if f.endswith(".py")
    ]

    outputs = [
        f for f in os.listdir(OUTPUT_FOLDER)
        if f.endswith(".json")
    ]

    return render_template(
        "index.html",
        scripts=scripts,
        outputs=outputs
    )


@app.route("/run-validation", methods=["POST"])
def run_validation():

    script_name = request.form.get("script")
    output_name = request.form.get("output")
    output_path = request.form.get("output_path", "").strip()

    script_path = os.path.abspath(os.path.join(VALIDATION_FOLDER, script_name))
    input_path = os.path.abspath(os.path.join(OUTPUT_FOLDER, output_name))

    if output_path:
        if not os.path.isabs(output_path):
            output_path = os.path.abspath(
                os.path.join(OUTPUT_FOLDER, output_path)
            )
        else:
            output_path = os.path.abspath(output_path)
    else:
        output_path = input_path

    outputs_dir = os.path.abspath(OUTPUT_FOLDER)
    if not (output_path == outputs_dir or output_path.startswith(outputs_dir + os.sep)):
        raise ValueError("Output path must be inside the outputs folder")

    if output_path and not os.path.exists(output_path):
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w') as f:
            pass

    try:

        # Dynamic Import
        spec = importlib.util.spec_from_file_location(
            "validator",
            script_path
        )

        validator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(validator)

        # Execute validation with flexible signature support
        validate_fn = validator.validate
        signature = inspect.signature(validate_fn)
        params = list(signature.parameters.keys())

        if len(params) == 2:
            result = validate_fn(input_path, output_path)
        elif len(params) == 1:
            param_name = params[0].lower()
            if "output" in param_name:
                result = validate_fn(output_path)
            else:
                result = validate_fn(input_path)
        else:
            raise ValueError("Unsupported validate() function signature")

        return jsonify({
            "success": True,
            "result": result
        })

    except Exception as e:

        return jsonify({
            "success": False,
            "error": str(e)
        })


@app.route('/favicon.ico')
def favicon():
    return '', 204


if __name__ == "__main__":
    app.run(debug=True)