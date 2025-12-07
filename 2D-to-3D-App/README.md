# 2D-to-3D-App

This repository contains a minimal scaffold for a full-stack app that converts 2D images (blueprints) into 3D models using ComfyUI and renders them in the browser with Three.js.

Structure:

- `backend/` — Flask backend, AI runner stubs, upload handling, and models storage
- `frontend/` — React + Vite frontend with upload form and Three.js viewer
- `comfyui/` — placeholder for your local ComfyUI instance and workflow JSON

Quick start (backend):

1. Create a Python virtualenv and install dependencies:

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install flask flask-cors requests pillow werkzeug
```

2. Run the backend:

```powershell
python backend/app.py
```

Quick start (frontend):

1. From the `frontend` folder install node deps and run dev server:

```powershell
cd frontend; npm install; npm run dev
```

Notes:
- Run a local ComfyUI instance on `http://127.0.0.1:8188` with an appropriate workflow capable of producing `.glb`/`.obj` files.
- The Flask endpoint POST `/upload` saves the uploaded image to `backend/uploads/`, calls the ComfyUI runner stub, and expects a file in `backend/static/models/`.
- Adjust `ai/comfyui_runner.py` to match the exact payload expected by your ComfyUI setup.
