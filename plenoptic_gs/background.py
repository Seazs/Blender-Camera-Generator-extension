# ------------------------------------------------------------------------
#    Dataset export in a background Blender process (the interface stays usable)
#
#    The current file is saved as a temporary copy, then `blender -b <copy> --python
#    <runner>` runs export.export_dataset on it. Progress lines printed by the export
#    ("[PlenoGS] i/n ...") are read by a modal timer operator that updates the panel.
# ------------------------------------------------------------------------
import json
import os
import pathlib
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

import bpy

from . import camera

ADDON_MODULE = __package__.rpartition(".")[0]   # e.g. "CamGen_v2"

_RUNNER = r'''
import json, sys, traceback
import addon_utils, bpy
args = sys.argv[sys.argv.index("--") + 1:]
addon, out_dir, device_json = args[0], args[1], args[2]
try:
    addon_utils.enable(addon, default_set=True)
    dev = json.loads(device_json)
    cy = bpy.context.preferences.addons.get("cycles")
    if cy and dev.get("backend") not in (None, "NONE"):
        prefs = cy.preferences
        prefs.compute_device_type = dev["backend"]
        prefs.refresh_devices()
        for d in prefs.devices:
            d.use = d.id in dev["devices"]
    mod = __import__(addon + ".plenoptic_gs.export", fromlist=["export"])
    bpy.context.scene.cg_plenogs.output_dir = out_dir
    out, stats = mod.export_dataset(bpy.context)
    warn = mod.disparity_warning(bpy.context.scene.cg_plenogs, stats)
    print("PLENOGS_RESULT " + json.dumps({"out": str(out), "warning": warn}), flush=True)
except Exception as e:
    traceback.print_exc()
    print("PLENOGS_ERROR " + str(e).replace("\n", " "), flush=True)
    sys.stdout.flush()
    import os
    os._exit(1)
'''

_PROGRESS = re.compile(r"\[PlenoGS\] (\d+)/(\d+) (.*)")


class _Job:
    def __init__(self):
        self.proc = None
        self.lines = queue.Queue()
        self.progress = 0.0
        self.status = ""
        self.result = None
        self.error = None
        self.tmp_dir = None
        self.log_path = None
        self.started = 0.0
        self.cancelled = False

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None


_job = _Job()


def job():
    return _job


def _reader(proc, q, log_path):
    with open(log_path, "w", encoding="utf-8") as log:
        for line in proc.stdout:
            log.write(line)
            log.flush()
            q.put(line.rstrip("\n"))


def _device_config(context):
    addon = context.preferences.addons.get("cycles")
    if addon is None:
        return {"backend": "NONE", "devices": []}
    prefs = addon.preferences
    return {"backend": prefs.compute_device_type,
            "devices": [d.id for d in prefs.devices if d.use]}


def start(context):
    """Launch the export of the current scene in a background Blender."""
    global _job
    if _job.running:
        raise RuntimeError("An export is already running")
    scene = context.scene
    if camera.get_camera(scene) is None:
        raise RuntimeError("Create the PlenoGS camera first")
    problem = camera.device_problem(context)
    if problem:
        raise RuntimeError(problem)
    p = scene.cg_plenogs
    out_dir = pathlib.Path(bpy.path.abspath(p.output_dir)).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    job_ = _Job()
    job_.tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix="plenogs_export_"))
    blend = job_.tmp_dir / "scene.blend"
    runner = job_.tmp_dir / "runner.py"
    runner.write_text(_RUNNER)
    # copy of the current state; relative paths remapped to stay valid
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=True, relative_remap=True,
                                check_existing=False)
    job_.log_path = out_dir / "export_log.txt"
    cmd = [bpy.app.binary_path, "-b", str(blend), "--python", str(runner), "--",
           ADDON_MODULE, str(out_dir) + os.sep, json.dumps(_device_config(context))]
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    job_.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace",
                                 creationflags=flags,
                                 env={**os.environ, "PYTHONUNBUFFERED": "1"})
    threading.Thread(target=_reader, args=(job_.proc, job_.lines, job_.log_path),
                     daemon=True).start()
    job_.status = "Starting Blender…"
    job_.started = time.time()
    _job = job_
    return job_


def poll():
    """Consume the process output. Returns True while the job runs."""
    j = _job
    while True:
        try:
            line = j.lines.get_nowait()
        except queue.Empty:
            break
        m = _PROGRESS.search(line)
        if m:
            i, n = int(m.group(1)), int(m.group(2))
            j.progress = i / max(n, 1)
            j.status = f"{m.group(3)}  ({i}/{n})"
        elif line.startswith("PLENOGS_RESULT "):
            j.result = json.loads(line[len("PLENOGS_RESULT "):])
        elif line.startswith("PLENOGS_ERROR "):
            j.error = line[len("PLENOGS_ERROR "):]
    if j.proc is not None and j.proc.poll() is not None and j.lines.empty():
        if j.result is None and j.error is None and not j.cancelled:
            j.error = f"Background Blender exited with code {j.proc.returncode} (see {j.log_path})"
        _cleanup(j)
        return False
    return True


def cancel():
    j = _job
    if j.running:
        j.cancelled = True
        j.proc.terminate()


def _cleanup(j):
    if j.tmp_dir and j.tmp_dir.exists():
        for f in j.tmp_dir.iterdir():
            try:
                f.unlink()
            except OSError:
                pass
        try:
            j.tmp_dir.rmdir()
        except OSError:
            pass


def _redraw():
    for wm in bpy.data.window_managers:
        for win in wm.windows:
            for area in win.screen.areas:
                if area.type == 'PROPERTIES':
                    area.tag_redraw()


class CAMGEN2_OT_PlenoGSExport(bpy.types.Operator):
    """Render every frame with the PlenoGS camera and write a PlenoGS/COLMAP dataset.
    Runs in a background Blender: this session stays usable (the scene is copied at launch)"""
    bl_idname = "camgen2.plenogs_export"
    bl_label = "Export Dataset"

    _timer = None

    def invoke(self, context, event):
        try:
            start(context)
        except RuntimeError as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.5, window=context.window)
        wm.modal_handler_add(self)
        self.report({'INFO'}, f"Export started in the background (log: {_job.log_path})")
        return {'RUNNING_MODAL'}

    def execute(self, context):
        return self.invoke(context, None)

    def modal(self, context, event):
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        running = poll()
        _redraw()
        if running:
            return {'PASS_THROUGH'}
        context.window_manager.event_timer_remove(self._timer)
        j = _job
        if j.cancelled:
            self.report({'WARNING'}, "Export cancelled")
            return {'CANCELLED'}
        if j.error:
            self.report({'ERROR'}, f"Export failed: {j.error}")
            return {'CANCELLED'}
        res = j.result or {}
        minutes = (time.time() - j.started) / 60.0
        if res.get("warning"):
            self.report({'WARNING'}, f"Dataset written to {res.get('out')} — {res['warning']}")
        else:
            self.report({'INFO'}, f"Dataset written to {res.get('out')} ({minutes:.1f} min)")
        return {'FINISHED'}


class CAMGEN2_OT_PlenoGSCancelExport(bpy.types.Operator):
    """Stop the running background export"""
    bl_idname = "camgen2.plenogs_cancel_export"
    bl_label = "Cancel Export"

    def execute(self, context):
        cancel()
        return {'FINISHED'}


classes = (CAMGEN2_OT_PlenoGSExport, CAMGEN2_OT_PlenoGSCancelExport)
