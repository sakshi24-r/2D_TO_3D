"""
Blender process script to convert/import a model and export a glTF (.glb) file.

This script is intended to be executed by Blender's bundled Python:

  blender --background --python blender_process.py -- <input_path> <output_path>

It supports importing `.obj`, `.fbx`, `.glb`/`.gltf` and exporting `.glb`.
"""
import sys
import os


def main(argv):
    if len(argv) < 2:
        print("Usage: blender --background --python blender_process.py -- <input_path> <output_path>")
        return 2

    input_path = argv[0]
    output_path = argv[1]

    if not os.path.exists(input_path):
        print(f"Input file does not exist: {input_path}")
        return 3

    try:
        import bpy
    except Exception as e:
        print("This script must be run with Blender's Python (bpy).", e)
        return 4

    # Clear default scene
    bpy.ops.wm.read_factory_settings(use_empty=True)

    ext = os.path.splitext(input_path)[1].lower()

    try:
        if ext == '.obj':
            bpy.ops.import_scene.obj(filepath=input_path)
        elif ext in ('.fbx',):
            bpy.ops.import_scene.fbx(filepath=input_path)
        elif ext in ('.glb', '.gltf'):
            bpy.ops.import_scene.gltf(filepath=input_path)
        else:
            print(f"Unsupported input extension: {ext}. Attempting generic import.")
            # Try GLTF importer as fallback
            try:
                bpy.ops.import_scene.gltf(filepath=input_path)
            except Exception:
                print("Generic import failed for", input_path)
                return 5

        # Optional: adjust scene, normals, scale, etc. here if needed

        # Ensure directory exists for output
        out_dir = os.path.dirname(output_path)
        if out_dir and not os.path.exists(out_dir):
            os.makedirs(out_dir, exist_ok=True)

        # Export to GLB
        bpy.ops.export_scene.gltf(filepath=output_path, export_format='GLB')
        print("Exported:", output_path)
        return 0
    except Exception as e:
        print("Blender processing failed:", e)
        return 6


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
