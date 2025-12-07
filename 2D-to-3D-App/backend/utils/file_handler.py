import os
from werkzeug.utils import secure_filename


def ensure_dirs(paths):
    for p in paths:
        os.makedirs(p, exist_ok=True)


def save_upload(file_storage, upload_folder: str) -> str:
    """Save an uploaded file (Flask FileStorage) into `upload_folder` and
    return the full path."""
    ensure_dirs([upload_folder])
    filename = secure_filename(file_storage.filename)
    if filename == "":
        raise ValueError("Invalid filename")
    out_path = os.path.join(upload_folder, filename)
    file_storage.save(out_path)
    return out_path
