"""Bounded local-camera discovery, called by the user's discovery request.

Each worker imports OpenCV, checks ONE index and releases it. Process isolation
lets a hung native driver call time out without leaving a capture thread in
Flask. No YOLO, application or database imports are used here.
"""

import atexit
import json
import logging
from pathlib import Path
import subprocess
import sys
from threading import Lock

_workers = set()
_workers_lock = Lock()


def close_probes():
    """Normal application shutdown must not leave a discovery worker behind."""
    with _workers_lock:
        workers = list(_workers)
    for worker in workers:
        try:
            if worker.poll() is None:
                worker.kill()
            worker.wait(timeout=1)
        except (OSError, subprocess.TimeoutExpired):
            logging.getLogger(__name__).warning('Camera probe did not finish shutdown cleanup', exc_info=True)


atexit.register(close_probes)


def run_probe(index, timeout):
    command = [sys.executable, str(Path(__file__).resolve()), str(index)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as worker:
        with _workers_lock:
            _workers.add(worker)
        try:
            try:
                stdout, stderr = worker.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.communicate()  # Reap the process before probing the next index.
                raise
            return subprocess.CompletedProcess(command, worker.returncode, stdout, stderr)
        finally:
            with _workers_lock:
                _workers.discard(worker)


def discover_cameras(limit, timeout):
    cameras, warnings = [], []
    for index in range(limit):
        try:
            completed = run_probe(index, timeout)
            lines = completed.stdout.strip().splitlines()
            result = json.loads(lines[-1]) if lines else {}
            if not isinstance(result, dict):
                raise ValueError('Invalid probe response')
            if completed.returncode == 0 and result.get('usable') is True:
                cameras.append(dict(index=index, label=f'Camera {index}'))
            elif completed.returncode != 0 or result.get('error'):
                warnings.append(f'Camera {index} could not be checked. Check camera permission and connection.')
        except subprocess.TimeoutExpired:
            # run_probe kills and waits for the worker; the OS closes its camera.
            warnings.append(f'Camera {index} probe timed out. Allow camera access, then refresh if this device is missing.')
        except (OSError, ValueError):
            warnings.append(f'Camera {index} probe failed. Check the project Python environment.')
    return cameras, warnings


def probe_camera(index):
    capture = None
    result = dict(usable=False)
    try:
        import cv2

        capture = cv2.VideoCapture(index)
        if capture.isOpened():
            success, frame = capture.read()
            result['usable'] = bool(success and frame is not None and frame.size)
    except Exception as error:
        result['error'] = type(error).__name__
    finally:
        if capture is not None:
            capture.release()
    return result


if __name__ == '__main__':
    # Only the user-run app's discovery endpoint starts these bounded workers.
    if len(sys.argv) != 2 or not sys.argv[1].isdigit() or not 0 <= int(sys.argv[1]) <= 4:
        raise SystemExit(2)
    print(json.dumps(probe_camera(int(sys.argv[1]))), flush=True)
