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
import tempfile

from s3_utils import (
    is_s3_path,
    parse_s3_path,
    s3_exists,
    download_s3,
    upload_dir_to_s3,
)


def load_dotenv(path=".env"):
    """
    Minimal .env loader so AWS credentials don't depend on per-terminal env vars.

    Reads KEY=VALUE lines from `path` (next to app.py) and puts them into
    os.environ. Existing environment variables are NOT overwritten, so a value
    you set explicitly in the shell still wins. boto3 then finds the AWS_*
    credentials automatically. No external dependency required.
    """
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
    if not os.path.isfile(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


load_dotenv()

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
    - script_path (required): Name of a local validation script in VALIDATION_FOLDER,
      or an s3://bucket/key URI pointing at a single script file
    - source_file_path (required): Local path or s3:// URI to the input file/folder
    - output_path (optional): Local dir/filename or s3:// prefix for output files
    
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

    # Temp dirs and S3 bookkeeping are tracked so we can clean up / upload later.
    temp_dirs = []
    script_is_s3 = is_s3_path(script_name)
    source_is_s3 = is_s3_path(source_path)
    output_is_s3 = is_s3_path(output_path)
    # What we show to the user / store in the DB (the s3:// URI, not the temp path)
    display_source = source_path
    # What we store in the DB for the script (the s3:// URI or the plain name)
    display_script = script_name

    # ---- Resolve the SCRIPT ----
    if script_is_s3:
        display_script = script_name.strip()
        try:
            if not s3_exists(display_script):
                return jsonify({
                    "status": "error",
                    "message": "Validation script not found",
                    "error": f"No object found at: {display_script}"
                }), 404
            script_temp = tempfile.mkdtemp(prefix="vs_s3_script_")
            temp_dirs.append(script_temp)
            # download_s3 returns the local file path for a single object
            script_path = download_s3(display_script, script_temp)
            if not os.path.isfile(script_path):
                raise FileNotFoundError(
                    f"Expected a single script file at {display_script}"
                )
        except Exception as e:
            for d in temp_dirs:
                shutil.rmtree(d, ignore_errors=True)
            return jsonify({
                "status": "error",
                "message": "Failed to read validation script from S3",
                "error": str(e)
            }), 400
    else:
        script_path = os.path.abspath(os.path.join(VALIDATION_FOLDER, script_name))
        if not os.path.isfile(script_path):
            return jsonify({
                "status": "error",
                "message": "Validation script not found",
                "error": f"Script '{script_name}' does not exist in '{VALIDATION_FOLDER}'"
            }), 404

    # ---- Resolve the SOURCE ----
    if source_is_s3:
        display_source = source_path.strip()
        try:
            if not s3_exists(display_source):
                return jsonify({
                    "status": "error",
                    "message": "Source path not found",
                    "error": f"No object or folder found at: {display_source}"
                }), 404
            src_temp = tempfile.mkdtemp(prefix="vs_s3_src_")
            temp_dirs.append(src_temp)
            # source_path becomes the LOCAL path substituted into the script
            source_path = download_s3(display_source, src_temp)
        except Exception as e:
            for d in temp_dirs:
                shutil.rmtree(d, ignore_errors=True)
            return jsonify({
                "status": "error",
                "message": "Failed to read source from S3",
                "error": str(e)
            }), 400
    else:
        source_path = os.path.abspath(source_path)
        if not os.path.exists(source_path):
            return jsonify({
                "status": "error",
                "message": "Source path not found",
                "error": f"Source file or folder does not exist: {source_path}"
            }), 404

    # ---- Resolve the OUTPUT location ----
    final_output_dir = OUTPUT_FOLDER  # local dir scripts actually write into
    display_output_dir = final_output_dir
    s3_output_dest = None             # s3:// prefix to upload results to
    output_filename = ""

    if output_is_s3:
        bucket, key = parse_s3_path(output_path)
        # If the key looks like a file (has an extension and no trailing slash),
        # treat its basename as the output filename and upload into its parent.
        if key and not key.endswith("/") and "." in os.path.basename(key):
            output_filename = os.path.basename(key)
            parent = key.rsplit("/", 1)[0] if "/" in key else ""
            s3_output_dest = f"s3://{bucket}/{parent}".rstrip("/")
        else:
            s3_output_dest = output_path.strip().rstrip("/")
        display_output_dir = s3_output_dest
        # Scripts write locally into a temp dir; we upload it to S3 afterwards.
        final_output_dir = tempfile.mkdtemp(prefix="vs_s3_out_")
        temp_dirs.append(final_output_dir)
    elif output_path:
        if not os.path.isabs(output_path):
            if os.path.sep in output_path or '/' in output_path:
                final_output_dir = os.path.join(OUTPUT_FOLDER, output_path)
                os.makedirs(final_output_dir, exist_ok=True)
            else:
                final_output_dir = OUTPUT_FOLDER
        else:
            final_output_dir = output_path
            os.makedirs(final_output_dir, exist_ok=True)
        display_output_dir = final_output_dir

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
        
        # For local outputs, derive the filename from output_path.
        # (For S3 outputs, output_filename was already set above.)
        if not output_is_s3:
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
        
        if not output_is_s3:
            for new_file in new_files_output:
                file_path = os.path.join(OUTPUT_FOLDER, new_file)
                if os.path.isfile(file_path):
                    output_files_list.append({
                        'filename': os.path.basename(new_file),
                        'path': file_path,
                        'source': 'output'
                    })

        # For S3 outputs, everything the script produced now lives in the temp
        # final_output_dir (root-created files were copied in above; files written
        # directly to OUTPUT_DIR_PATH landed there too). Upload it all to S3 and
        # replace the local paths with the resulting s3:// URIs.
        if output_is_s3:
            uploaded = upload_dir_to_s3(final_output_dir, s3_output_dest)
            output_files_list = [{
                'filename': u['filename'],
                'path': u['s3_uri'],
                'source': 's3'
            } for u in uploaded]

        # Save to database (store the display paths — s3:// URIs, not temp dirs)
        validation_run = ValidationRun(
            script=display_script,
            output=display_source,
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

        for d in temp_dirs:
            shutil.rmtree(d, ignore_errors=True)

        return jsonify({
            "status": "success",
            "run_id": validation_run.id,
            "message": "Validation executed successfully",
            "data": {
                "source_path": display_source,
                "output_dir": display_output_dir,
                "validation_output": output_text,
                "output_files": output_files_list,
                "files_count": len(output_files_list)
            }
        }), 200

    except Exception as e:
        sys.stdout = old_stdout

        for d in temp_dirs:
            shutil.rmtree(d, ignore_errors=True)

        validation_run = ValidationRun(
            script=display_script,
            output=display_source,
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