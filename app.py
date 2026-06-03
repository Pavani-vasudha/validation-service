from flask import Flask, render_template, request, jsonify
import inspect
import os
import importlib.util
from pathlib import Path
import io
import sys

app = Flask(__name__)

VALIDATION_FOLDER = "validations"
OUTPUT_FOLDER = "outputs"


@app.route("/")
def index():

    scripts = [
        f for f in os.listdir(VALIDATION_FOLDER)
        if f.endswith(".py")
    ]

    # outputs = [
    #     f for f in os.listdir(OUTPUT_FOLDER)
    #     if f.endswith(".json")
    # ]
    ALLOWED_INPUT_EXTENSIONS = (
        ".json",
        ".jpg",
        ".jpeg",
        ".png",
    )
    outputs = [
        os.path.abspath(os.path.join(OUTPUT_FOLDER, f))
        for f in os.listdir(OUTPUT_FOLDER)
        # if f.lower().endswith(ALLOWED_INPUT_EXTENSIONS)
    ]

    return render_template(
        "index.html",
        scripts=scripts,
        outputs=outputs
    )


@app.route("/run-validation", methods=["POST"])
def run_validation():

    script_name = request.form.get("script")
    source_path = request.form.get("output")
    output_path = request.form.get("output_path", "").strip()

    script_path = os.path.abspath(os.path.join(VALIDATION_FOLDER, script_name))
    # input_path = os.path.abspath(os.path.join(OUTPUT_FOLDER, output_name))
    source_path = os.path.abspath(source_path)

    try:
        # Read original script
        with open(script_path, "r", encoding="utf-8") as file:
            script_content = file.read()

        # Replace dynamic placeholder
        updated_script = script_content.replace(
            r"SOURCE_FILE_PATH",
            source_path.replace("\\", "\\\\")
        )

        # Capture stdout
        captured_output = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured_output

        try:
            exec_globals = {}
            exec(updated_script, exec_globals)
        finally:
            sys.stdout = old_stdout

        output = captured_output.getvalue()

        return jsonify({
            "success": True,
            "message": "Validation script executed successfully",
            "source_path": source_path,
            "output": output
        })

    except Exception as e:
        sys.stdout = old_stdout
        return jsonify({
            "success": False,
            "error": str(e),
            "output": ""
        })


@app.route('/favicon.ico')
def favicon():
    return '', 204


if __name__ == "__main__":
    app.run(debug=True)