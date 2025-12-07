import json
import os
import time
import logging
from typing import Any, Dict, Optional

import requests
import shutil
import uuid

from utils.file_handler import ensure_dirs
from .blender_script import run_blender_processing

LOG = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

COMFYUI_PROMPT_ENDPOINT = "http://127.0.0.1:8188/api/prompt"
COMFYUI_HISTORY_ENDPOINT = "http://127.0.0.1:8188/api/history"


def load_workflow(path: str) -> Dict[str, Any]:
    """Load a ComfyUI workflow JSON from `path` and return as dict."""
    LOG.info("Loading workflow from %s", path)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Workflow file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        wf = json.load(f)
    return wf


def _iter_nodes(workflow: Dict[str, Any]):
    """Yield (node_id, node_dict) for workflows that store nodes as dict or list."""
    nodes = workflow.get("nodes")
    if nodes is None:
        # Some exports may use top-level list
        nodes = workflow.get("graph") or []
    if isinstance(nodes, dict):
        for nid, node in nodes.items():
            yield nid, node
    elif isinstance(nodes, list):
        for node in nodes:
            nid = node.get("id") or node.get("node_id") or None
            yield nid, node


def find_node_by_name(workflow: Dict[str, Any], candidate_names) -> Optional[Dict[str, Any]]:
    """Find first node whose name/title/label matches any of candidate_names (case-insensitive)."""
    candidates = [c.lower() for c in candidate_names]
    for nid, node in _iter_nodes(workflow):
        if not isinstance(node, dict):
            continue
        for key in ("name", "label", "title", "type"):
            val = node.get(key)
            if isinstance(val, str) and val.lower() in candidates:
                LOG.debug("Found node by %s=%s (id=%s)", key, val, nid)
                return node
    # fallback: search in node['title'] contains candidate
    for nid, node in _iter_nodes(workflow):
        if not isinstance(node, dict):
            continue
        for key in ("name", "label", "title", "type"):
            val = node.get(key)
            if isinstance(val, str):
                for c in candidates:
                    if c in val.lower():
                        LOG.debug("Found node by substring %s in %s (id=%s)", c, val, nid)
                        return node
    return None


def _set_possible_fields(node: Dict[str, Any], value: Any, possible_keys=None) -> bool:
    """Try common locations in a node to set a file/path value. Returns True if set."""
    if possible_keys is None:
        possible_keys = ["path", "filepath", "file", "filename", "output_path", "save_path", "out", "value"]

    # 1. direct keys
    for k in possible_keys:
        if k in node and isinstance(node[k], (str, type(value))):
            node[k] = value
            return True

    # 2. settings dict
    settings = node.get("settings") or node.get("params") or node.get("properties")
    if isinstance(settings, dict):
        for k in possible_keys:
            if k in settings:
                settings[k] = value
                return True

    # 3. args list
    args = node.get("args") or node.get("inputs")
    if isinstance(args, list) and len(args) > 0:
        # try to replace first string-like arg
        for i, a in enumerate(args):
            if isinstance(a, str):
                args[i] = value
                return True

    # 4. generic field search
    for k, v in node.items():
        if isinstance(v, str) and any(pk in k.lower() for pk in possible_keys):
            node[k] = value
            return True

    return False


def inject_inputs(workflow: Dict[str, Any], image_path: str, output_path: str) -> Dict[str, Any]:
    """
    Insert the `image_path` into the Load Image node and `output_path`
    into the Save3DModel node. Mutates and returns the workflow dict.
    """
    LOG.info("Injecting inputs into workflow: image=%s output=%s", image_path, output_path)

    load_node = find_node_by_name(workflow, ["Load Image", "LoadImage", "Image Loader", "LoadImageNode"]) or find_node_by_name(workflow, ["Image"])
    save_node = find_node_by_name(workflow, ["Save3DModel", "Save 3D Model", "Save3D", "SaveModel", "Save 3D"])

    if not load_node:
        LOG.warning("Load Image node not found in workflow; continuing without injecting image path")
    else:
        set_ok = _set_possible_fields(load_node, image_path)
        if not set_ok:
            LOG.warning("Could not inject image path into Load Image node; attempted many locations")
        else:
            LOG.info("Injected image path into Load Image node")

    if not save_node:
        LOG.warning("Save3DModel node not found in workflow; continuing without injecting output path")
    else:
        set_ok = _set_possible_fields(save_node, output_path, possible_keys=["output_path", "path", "filepath", "filename", "save_path"])
        if not set_ok:
            LOG.warning("Could not inject output path into Save3DModel node; attempted many locations")
        else:
            LOG.info("Injected output path into Save3DModel node")

    return workflow


def send_prompt(workflow: Dict[str, Any], endpoint: str = COMFYUI_PROMPT_ENDPOINT, timeout: int = 300) -> str:
    """Send the modified workflow to ComfyUI and return the `prompt_id`.

    Raises RuntimeError on failure.
    """
    LOG.info("Sending workflow to ComfyUI at %s", endpoint)
    try:
        resp = requests.post(endpoint, json={"workflow": workflow}, timeout=timeout)
        resp.raise_for_status()
    except Exception as e:
        LOG.exception("Failed to POST workflow to ComfyUI: %s", e)
        raise RuntimeError(f"ComfyUI POST failed: {e}")

    data = resp.json()
    # Try common keys
    prompt_id = None
    for k in ("id", "prompt_id", "promptId", "result", "data"):
        if isinstance(data, dict) and k in data:
            candidate = data[k]
            if isinstance(candidate, str):
                prompt_id = candidate
                break
            if isinstance(candidate, dict) and "id" in candidate:
                prompt_id = candidate["id"]
                break

    # fallback: if response is a string
    if not prompt_id and isinstance(data, str):
        prompt_id = data

    if not prompt_id:
        LOG.error("Could not determine prompt id from response: %s", data)
        raise RuntimeError("ComfyUI returned unexpected response, no prompt id found")

    LOG.info("ComfyUI prompt submitted; prompt_id=%s", prompt_id)
    return str(prompt_id)


def wait_for_output(prompt_id: str, expected_output_path: str, poll_interval: float = 2.0, api_timeout: int = 300, filesystem_timeout: int = 180) -> str:
    """
    Poll ComfyUI history for prompt_id until record indicates output produced,
    then wait for the file to appear on disk at expected_output_path.

    Returns the path to the produced file.
    """
    LOG.info("Polling ComfyUI history for prompt_id=%s", prompt_id)
    history_url = f"{COMFYUI_HISTORY_ENDPOINT}/{prompt_id}"
    start = time.time()
    found_output = None

    while time.time() - start < api_timeout:
        try:
            resp = requests.get(history_url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            LOG.debug("History poll failed (will retry): %s", e)
            time.sleep(poll_interval)
            continue

        # The history response format varies; do a deep search for filenames
        def search_for_files(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, str) and (v.lower().endswith('.glb') or v.lower().endswith('.gltf') or v.lower().endswith('.obj') or v.lower().endswith('.fbx')):
                        yield v
                    else:
                        yield from search_for_files(v)
            elif isinstance(obj, list):
                for item in obj:
                    yield from search_for_files(item)

        for f in search_for_files(data):
            LOG.debug("History mentions file: %s", f)
            # If the history contains the expected absolute path or filename, accept
            try:
                f_lower = f.lower()
            except Exception:
                f_lower = ''

            if os.path.basename(f) == os.path.basename(expected_output_path) or os.path.basename(f).lower().endswith(('.glb', '.gltf', '.obj', '.fbx')):
                found_output = f
                break

        if found_output:
            LOG.info("ComfyUI history reports output: %s", found_output)
            break

        time.sleep(poll_interval)

    # If history didn't explicitly report a file, we'll still watch for the expected path
    if not found_output:
        LOG.warning("Timed out waiting for ComfyUI to report output in history (timeout %s s) — will still watch for expected path", api_timeout)

    # Wait for filesystem file to exist. If history provided a filename, try to resolve it relative
    fs_start = time.time()
    expected_dir = os.path.dirname(expected_output_path)
    while time.time() - fs_start < filesystem_timeout:
        # 1) If history reported a filename, check resolved locations
        if found_output:
            candidate = found_output
            # if it's absolute and exists
            if os.path.isabs(candidate) and os.path.exists(candidate):
                LOG.info("Found output file on disk (absolute): %s", candidate)
                return os.path.abspath(candidate)
            # otherwise, try resolving within expected_dir
            candidate_basename = os.path.basename(candidate)
            candidate_path = os.path.join(expected_dir, candidate_basename)
            if os.path.exists(candidate_path):
                LOG.info("Found output file on disk (resolved): %s", candidate_path)
                return os.path.abspath(candidate_path)

        # 2) check expected_output_path directly
        if os.path.exists(expected_output_path):
            LOG.info("Found expected output file on disk: %s", expected_output_path)
            return os.path.abspath(expected_output_path)

        time.sleep(poll_interval)

    raise RuntimeError(f"Timed out waiting for output file on disk: {expected_output_path}")


def generate_3d_model(input_image_path: str, output_path: str, workflow_path: str = None, blender_exe: str = None) -> str:
    """
    High-level helper that loads `comfyui/workflow.json`, injects `input_image_path`
    and `output_path`, sends the prompt to ComfyUI, polls for completion, converts
    the produced model to `.glb` via Blender when needed, copies the final `.glb`
    into `backend/static/models` and `backend/uploads/models`, and returns the
    absolute path to the final `.glb` file.

    - If ComfyUI already produces a `.glb`/`.gltf`, it is copied to the final
      location and returned.
    - If ComfyUI produces `.obj` or `.fbx`, Blender is invoked to convert to
      `.glb` and the converted file is returned.
    """
    workflow_path = workflow_path or os.path.join(os.path.dirname(__file__), os.pardir, "comfyui", "workflow.json")
    workflow_path = os.path.abspath(workflow_path)
    LOG.info("Generating 3D model for %s -> %s using workflow %s", input_image_path, output_path, workflow_path)

    workflow = load_workflow(workflow_path)
    # Ensure output_path is absolute so ComfyUI writes to the expected location
    output_path = os.path.abspath(output_path)
    workflow = inject_inputs(workflow, os.path.abspath(input_image_path), output_path)

    prompt_id = send_prompt(workflow)

    # Wait for ComfyUI to report and/or write an output file
    produced_path = wait_for_output(prompt_id, output_path)
    produced_path = os.path.abspath(produced_path)
    LOG.info("ComfyUI produced file: %s", produced_path)

    # Prepare target directories
    backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
    static_models_dir = os.path.join(backend_root, "static", "models")
    uploads_models_dir = os.path.join(backend_root, "uploads", "models")
    ensure_dirs([static_models_dir, uploads_models_dir])

    ext = os.path.splitext(produced_path)[1].lower()
    # Ensure final filename is a unique .glb in static_models_dir
    final_basename = f"{uuid.uuid4().hex}.glb"
    final_static_path = os.path.join(static_models_dir, final_basename)
    final_uploads_path = os.path.join(uploads_models_dir, final_basename)

    # If produced is already glb/gltf, copy to static models and uploads
    if ext in (".glb", ".gltf"):
        LOG.info("Produced file is already glTF: %s. Copying to final location.", produced_path)
        shutil.copy2(produced_path, final_static_path)
        shutil.copy2(final_static_path, final_uploads_path)
        return final_static_path

    # If produced is OBJ or FBX, convert via Blender
    if ext in (".obj", ".fbx"):
        LOG.info("Produced file is %s; converting to .glb via Blender", ext)
        blender_bin = blender_exe or os.environ.get("BLENDER_EXE", "blender")
        try:
            run_blender_processing(produced_path, final_static_path, blender_exe=blender_bin)
        except Exception as e:
            LOG.exception("Blender conversion failed: %s", e)
            raise
        # copy into uploads folder as well
        shutil.copy2(final_static_path, final_uploads_path)
        return final_static_path

    # Unknown extension: attempt to copy the produced file as .glb if possible
    LOG.warning("Produced file has unexpected extension %s — attempting to copy as .glb", ext)
    try:
        shutil.copy2(produced_path, final_static_path)
        shutil.copy2(final_static_path, final_uploads_path)
        return final_static_path
    except Exception as e:
        LOG.exception("Failed to copy produced file to final location: %s", e)
        raise

