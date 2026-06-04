from flask import Flask, render_template, request, jsonify
import inspect
import os
import importlib.util
from pathlib import Path
import io
import sys
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
import shutil
import glob

app = Flask(__name__)

# Database configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///validation_runs.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

VALIDATION_FOLDER = "validations"
OUTPUT_FOLDER = "outputs"


# Database Models
class ValidationRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    script = db.Column(db.String(255), nullable=False)
    output = db.Column(db.String(1000), nullable=False)
    validation_output = db.Column(db.Text, nullable=True)
    success = db.Column(db.Boolean, default=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    output_files = db.relationship('OutputFile', backref='validation_run', lazy=True, cascade='all, delete-orphan')

    def __repr__(self):
        return f'<ValidationRun {self.id}>'

    def to_dict(self):
        return {
            'id': self.id,
            'script_path': self.script,
            'source_file_path': self.output,
            'validation_output': self.validation_output,
            'success': self.success,
            'error_message': self.error_message,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'output_files': [f.to_dict() for f in self.output_files],
            'files_count': len(self.output_files)
        }


class OutputFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    validation_run_id = db.Column(db.Integer, db.ForeignKey('validation_run.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    file_path = db.Column(db.String(1000), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<OutputFile {self.filename}>'

    def to_dict(self):
        return {
            'filename': self.filename,
            'path': self.file_path,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S')
        }


# Initialize database
with app.app_context():
    db.create_all()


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


@app.route("/history")
def history():
    """View validation history page"""
    return render_template("history.html")


@app.route("/api-docs")
def api_docs():
    """API Documentation page"""
    return render_template("api_docs.html")


# ============ API ENDPOINTS ============

@app.route("/api/validate", methods=["POST"])
def api_validate():
    """
    API endpoint to run validation script
    
    Request body (JSON or form-data):
    - script_path (required): Name of the validation script
    - source_file_path (required): Path to input file
    - output_path (optional): Directory/filename where output files should be saved
    
    Returns:
    {
        "status": "success" or "error",
        "run_id": <id>,
        "message": <message>,
        "data": {
            "source_path": <path>,
            "output_dir": <directory>,
            "validation_output": <script output>,
            "output_files": [
                {
                    "filename": <name>,
                    "path": <full path>
                }
            ]
        },
        "error": <error message if status is error>
    }
    """
    # Support both JSON and form-data
    if request.is_json:
        script_name = request.json.get("script_path")
        source_path = request.json.get("source_file_path")
        output_path = (request.json.get("output_path") or "").strip()
    else:
        script_name = request.form.get("script_path")
        source_path = request.form.get("source_file_path")
        output_path = (request.form.get("output_path") or "").strip()

    # Validate mandatory fields and return clear messages
    missing_fields = []
    if not script_name or not str(script_name).strip():
        missing_fields.append("script_path")
    if not source_path or not str(source_path).strip():
        missing_fields.append("source_file_path")

    if missing_fields:
        return jsonify({
            "status": "error",
            "message": "Missing required field(s): " + ", ".join(missing_fields),
            "error": "These mandatory fields are required: " + ", ".join(missing_fields)
        }), 400

    script_path = os.path.abspath(os.path.join(VALIDATION_FOLDER, script_name))
    source_path = os.path.abspath(source_path)

    # Ensure the referenced script and source actually exist before running
    if not os.path.isfile(script_path):
        return jsonify({
            "status": "error",
            "message": "Validation script not found",
            "error": f"Script '{script_name}' does not exist in '{VALIDATION_FOLDER}'"
        }), 404

    if not os.path.exists(source_path):
        return jsonify({
            "status": "error",
            "message": "Source path not found",
            "error": f"Source file or folder does not exist: {source_path}"
        }), 404

    # Create output directory if specified and doesn't exist
    final_output_dir = OUTPUT_FOLDER
    if output_path:
        if not os.path.isabs(output_path):
            if os.path.sep in output_path or '/' in output_path:
                final_output_dir = os.path.join(OUTPUT_FOLDER, output_path)
                os.makedirs(final_output_dir, exist_ok=True)
            else:
                final_output_dir = OUTPUT_FOLDER
        else:
            final_output_dir = output_path
            os.makedirs(final_output_dir, exist_ok=True)

    try:
        # Get all files before execution (recursively)
        def get_all_files(directory):
            """Get all files in directory tree"""
            all_files = {}
            for root, dirs, files in os.walk(directory):
                for file in files:
                    file_path = os.path.join(root, file)
                    rel_path = os.path.relpath(file_path, directory)
                    try:
                        all_files[rel_path] = os.path.getmtime(file_path)
                    except:
                        pass
            return all_files

        initial_files_root = get_all_files(".")
        initial_files_output = get_all_files(OUTPUT_FOLDER) if os.path.exists(OUTPUT_FOLDER) else {}

        # Read and prepare script
        with open(script_path, "r", encoding="utf-8") as file:
            script_content = file.read()

        updated_script = script_content.replace(
            r"SOURCE_FILE_PATH",
            source_path.replace("\\", "\\\\")
        )
        
        updated_script = updated_script.replace(
            r"OUTPUT_DIR_PATH",
            final_output_dir.replace("\\", "\\\\")
        )
        
        output_filename = ""
        if output_path and (os.path.sep in output_path or '/' in output_path):
            output_filename = os.path.basename(output_path)
        elif output_path and not (os.path.sep in output_path or '/' in output_path):
            output_filename = output_path
        
        if output_filename:
            updated_script = updated_script.replace(
                r"OUTPUT_FILENAME",
                output_filename
            )

        # Execute script with output capture
        captured_output = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured_output

        try:
            exec_globals = {}
            exec(updated_script, exec_globals)
        finally:
            sys.stdout = old_stdout

        output_text = captured_output.getvalue()

        # Find newly created files
        final_files_root = get_all_files(".")
        final_files_output = get_all_files(OUTPUT_FOLDER) if os.path.exists(OUTPUT_FOLDER) else {}
        
        # Detect files that were created OR modified during execution.
        # Membership-only checks miss re-runs where the report file already
        # exists in the working directory, so compare mtimes too.
        new_files_root = {}
        for file_path, mtime in final_files_root.items():
            if file_path not in initial_files_root or initial_files_root[file_path] != mtime:
                new_files_root[file_path] = mtime

        new_files_output = {}
        for file_path, mtime in final_files_output.items():
            if file_path not in initial_files_output or initial_files_output[file_path] != mtime:
                new_files_output[file_path] = mtime
        
        output_files_list = []
        
        for new_file in new_files_root:
            src_path = os.path.abspath(new_file)
            if os.path.isfile(src_path):
                filename = os.path.basename(new_file)
                dst_path = os.path.join(final_output_dir, filename)
                try:
                    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                    shutil.copy2(src_path, dst_path)
                    output_files_list.append({
                        'filename': filename,
                        'path': dst_path,
                        'source': 'root'
                    })
                except Exception as e:
                    pass
        
        for new_file in new_files_output:
            file_path = os.path.join(OUTPUT_FOLDER, new_file)
            if os.path.isfile(file_path):
                output_files_list.append({
                    'filename': os.path.basename(new_file),
                    'path': file_path,
                    'source': 'output'
                })

        # Save to database
        validation_run = ValidationRun(
            script=script_name,
            output=source_path,
            validation_output=output_text,
            success=True,
            error_message=None
        )
        db.session.add(validation_run)
        db.session.flush()

        for file_info in output_files_list:
            output_file = OutputFile(
                validation_run_id=validation_run.id,
                filename=file_info['filename'],
                file_path=file_info['path']
            )
            db.session.add(output_file)

        db.session.commit()

        return jsonify({
            "status": "success",
            "run_id": validation_run.id,
            "message": "Validation executed successfully",
            "data": {
                "source_path": source_path,
                "output_dir": final_output_dir,
                "validation_output": output_text,
                "output_files": output_files_list,
                "files_count": len(output_files_list)
            }
        }), 200

    except Exception as e:
        sys.stdout = old_stdout
        
        validation_run = ValidationRun(
            script=script_name,
            output=source_path,
            validation_output="",
            success=False,
            error_message=str(e)
        )
        db.session.add(validation_run)
        db.session.commit()
        
        import traceback
        return jsonify({
            "status": "error",
            "run_id": validation_run.id,
            "message": "Validation failed",
            "error": str(e),
            "details": traceback.format_exc()
        }), 400


@app.route("/api/validations", methods=["GET"])
def api_validations():
    """
    Get validation history with pagination
    
    Query parameters:
    - page (optional, default=1): Page number
    - per_page (optional, default=20): Items per page
    
    Returns:
    {
        "status": "success",
        "data": {
            "total": <total count>,
            "pages": <total pages>,
            "current_page": <current page>,
            "per_page": <items per page>,
            "validations": [
                {
                    "id": <id>,
                    "script": <script name>,
                    "output": <input path>,
                    "success": <bool>,
                    "files_count": <count>,
                    "created_at": <timestamp>,
                    "output_files": [...]
                }
            ]
        }
    }
    """
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    
    runs = ValidationRun.query.order_by(ValidationRun.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return jsonify({
        'status': 'success',
        'data': {
            'total': runs.total,
            'pages': runs.pages,
            'current_page': page,
            'per_page': per_page,
            'validations': [run.to_dict() for run in runs.items]
        }
    }), 200


@app.route("/api/validations/<int:run_id>", methods=["GET"])
def api_validation_detail(run_id):
    """
    Get specific validation run details
    
    Returns:
    {
        "status": "success",
        "data": {
            "id": <id>,
            "script": <script name>,
            "output": <input path>,
            "success": <bool>,
            "validation_output": <output>,
            "error_message": <error if any>,
            "files_count": <count>,
            "created_at": <timestamp>,
            "output_files": [
                {
                    "filename": <name>,
                    "path": <full path>,
                    "created_at": <timestamp>
                }
            ]
        }
    }
    """
    run = ValidationRun.query.get_or_404(run_id)
    return jsonify({
        'status': 'success',
        'data': run.to_dict()
    }), 200


# ============ LEGACY ENDPOINTS (for form compatibility) ============

@app.route("/run-validation", methods=["POST"])
def run_validation():
    """
    Legacy endpoint for form submission
    Wrapper around /api/validate that converts response format
    """
    # Create a JSON request and call the new API
    api_request = {
        "script_path": request.form.get("script_path"),
        "source_file_path": request.form.get("source_file_path"),
        "output_path": request.form.get("output_path", "").strip()
    }
    
    # Call the new API with JSON request
    with app.test_request_context(
        '/api/validate',
        method='POST',
        json=api_request,
        content_type='application/json'
    ):
        api_response, status_code = api_validate()
    
    # Extract data from API response and convert to legacy format for form compatibility
    response_data = api_response.get_json()
    
    if response_data.get('status') == 'success':
        return jsonify({
            "success": True,
            "message": response_data.get('message'),
            "source_path": response_data['data'].get('source_path'),
            "output": response_data['data'].get('validation_output'),
            "output_files": response_data['data'].get('output_files'),
            "run_id": response_data.get('run_id'),
            "output_dir": response_data['data'].get('output_dir')
        })
    else:
        return jsonify({
            "success": False,
            "error": response_data.get('error'),
            "details": response_data.get('details'),
            "output": "",
            "output_files": [],
            "run_id": response_data.get('run_id')
        })


@app.route('/favicon.ico')
def favicon():
    return '', 204


@app.route('/validation-history', methods=['GET'])
def validation_history():
    """Get all validation runs from database"""
    page = request.args.get('page', 1, type=int)
    per_page = 20
    
    runs = ValidationRun.query.order_by(ValidationRun.created_at.desc()).paginate(page=page, per_page=per_page)
    
    return jsonify({
        'total': runs.total,
        'pages': runs.pages,
        'current_page': page,
        'runs': [run.to_dict() for run in runs.items]
    })


@app.route('/validation-run/<int:run_id>', methods=['GET'])
def validation_run_detail(run_id):
    """Get a specific validation run"""
    run = ValidationRun.query.get_or_404(run_id)
    return jsonify(run.to_dict())


if __name__ == "__main__":
    app.run(debug=True)