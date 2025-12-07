import subprocess
import os


def run_blender_processing(input_model_path: str, output_model_path: str, blender_exe: str = "blender"):
    """
    Optional: run Blender in background to post-process or convert model formats.
    This function assumes a separate Blender Python script handles reading `input_model_path`
    and writing `output_model_path`.
    """
    script = os.path.join(os.path.dirname(__file__), "blender_process.py")
    cmd = [blender_exe, "--background", "--python", script, "--", input_model_path, output_model_path]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Blender failed: {result.stderr}")
    return output_model_path
