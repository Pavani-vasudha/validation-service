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
            'script': self.script,
            'output': self.output,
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


@app.route("/run-validation", methods=["POST"])
def run_validation():

    script_name = request.form.get("script")
    source_path = request.form.get("output")
    output_path = request.form.get("output_path", "").strip()

    script_path = os.path.abspath(os.path.join(VALIDATION_FOLDER, script_name))
    source_path = os.path.abspath(source_path)

    # Create output directory if specified and doesn't exist
    final_output_dir = OUTPUT_FOLDER
    if output_path:
        # If it's a relative path, make it relative to OUTPUT_FOLDER
        if not os.path.isabs(output_path):
            # Check if it's a filename (no path separators) or a directory path
            if os.path.sep in output_path or '/' in output_path:
                # It's a path, create the directory
                final_output_dir = os.path.join(OUTPUT_FOLDER, output_path)
                os.makedirs(final_output_dir, exist_ok=True)
            else:
                # It's just a filename, use outputs folder
                final_output_dir = OUTPUT_FOLDER
        else:
            # Absolute path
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

        # Track files before execution
        initial_files_root = get_all_files(".")
        initial_files_output = get_all_files(OUTPUT_FOLDER) if os.path.exists(OUTPUT_FOLDER) else {}

        # Read original script
        with open(script_path, "r", encoding="utf-8") as file:
            script_content = file.read()

        # Replace dynamic placeholders
        updated_script = script_content.replace(
            r"SOURCE_FILE_PATH",
            source_path.replace("\\", "\\\\")
        )
        
        # Pass output directory and filename to script
        updated_script = updated_script.replace(
            r"OUTPUT_DIR_PATH",
            final_output_dir.replace("\\", "\\\\")
        )
        
        # Extract filename from output_path if provided
        output_filename = ""
        if output_path and (os.path.sep in output_path or '/' in output_path):
            # It's a path with filename
            output_filename = os.path.basename(output_path)
        elif output_path and not (os.path.sep in output_path or '/' in output_path):
            # It's just a filename
            output_filename = output_path
        
        if output_filename:
            updated_script = updated_script.replace(
                r"OUTPUT_FILENAME",
                output_filename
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

        output_text = captured_output.getvalue()

        # Find newly created files
        final_files_root = get_all_files(".")
        final_files_output = get_all_files(OUTPUT_FOLDER) if os.path.exists(OUTPUT_FOLDER) else {}
        
        # Find new files in current directory
        new_files_root = {}
        for file_path, mtime in final_files_root.items():
            if file_path not in initial_files_root:
                new_files_root[file_path] = mtime
        
        # Find new files in output directory
        new_files_output = {}
        for file_path, mtime in final_files_output.items():
            if file_path not in initial_files_output:
                new_files_output[file_path] = mtime
        
        output_files_list = []
        
        # Copy files from root to output directory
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
                    print(f"Failed to copy {src_path}: {e}", file=sys.stderr)
        
        # Track files already in output directory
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
        db.session.flush()  # Flush to get the ID

        # Save output files to database
        for file_info in output_files_list:
            output_file = OutputFile(
                validation_run_id=validation_run.id,
                filename=file_info['filename'],
                file_path=file_info['path']
            )
            db.session.add(output_file)

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Validation script executed successfully",
            "source_path": source_path,
            "output": output_text,
            "output_files": output_files_list,
            "run_id": validation_run.id,
            "output_dir": final_output_dir
        })

    except Exception as e:
        sys.stdout = old_stdout
        
        # Save error to database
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
            "success": False,
            "error": str(e),
            "details": traceback.format_exc(),
            "output": "",
            "output_files": [],
            "run_id": validation_run.id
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