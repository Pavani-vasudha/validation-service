from flask import Flask, render_template, request, jsonify
import inspect
import os
import importlib.util
from pathlib import Path
import io
import sys
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)

# Database configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///validation_runs.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

VALIDATION_FOLDER = "validations"
OUTPUT_FOLDER = "outputs"


# Database Model
class ValidationRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    script = db.Column(db.String(255), nullable=False)
    output = db.Column(db.String(1000), nullable=False)
    validation_output = db.Column(db.Text, nullable=True)
    success = db.Column(db.Boolean, default=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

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

        output_text = captured_output.getvalue()

        # Save to database
        validation_run = ValidationRun(
            script=script_name,
            output=source_path,
            validation_output=output_text,
            success=True,
            error_message=None
        )
        db.session.add(validation_run)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Validation script executed successfully",
            "source_path": source_path,
            "output": output_text,
            "run_id": validation_run.id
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
        
        return jsonify({
            "success": False,
            "error": str(e),
            "output": "",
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