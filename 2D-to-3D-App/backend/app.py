import os
import uuid
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

from ai.comfyui_runner import generate_3d_model
from utils.file_handler import save_upload, ensure_dirs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
MODEL_FOLDER = os.path.join(BASE_DIR, "static", "models")

ensure_dirs([UPLOAD_FOLDER, MODEL_FOLDER])

app = Flask(__name__)
CORS(app)


@app.route("/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"error": "no file part"}), 400
    f = request.files["file"]
    if f.filename == "":
        return jsonify({"error": "no selected file"}), 400

    input_path = save_upload(f, UPLOAD_FOLDER)

    # Generate a unique output filename
    out_basename = f"{uuid.uuid4().hex}.glb"
    output_path = os.path.join(MODEL_FOLDER, out_basename)

    try:
        # Call ComfyUI runner (this should place a .glb or .obj at output_path)
        generated = generate_3d_model(input_path, output_path)
        # If generator returns a filename, use it; otherwise assume our output_path
        filename = os.path.basename(generated or output_path)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"model_url": f"/models/{filename}", "filename": filename}), 200


@app.route("/models/<path:filename>")
def models(filename):
    return send_from_directory(MODEL_FOLDER, filename, as_attachment=False)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
