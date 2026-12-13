"""Offline synthetic-dim benchmark using Ultralytics' bundled bus image.

Run: .venv/bin/python tools/benchmark_low_light.py
These translated still frames are not a real night-camera recording. Timing
excludes camera capture, JPEG encoding, browser display, and network transfer.
"""

import json
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np

from app import detector
from low_light import LowLightEnhancer
from tracker import TrackingSession
from ultralytics.utils import ASSETS


def main():
    image = cv2.resize(cv2.imread(str(ASSETS / 'bus.jpg')), (608, 800))
    dim = np.clip(image.astype(np.float32) * .16, 0, 255).astype(np.uint8)
    frames = [cv2.warpAffine(dim, np.float32([[1, 0, index * .5], [0, 1, 0]]),
                            (608, 800), borderMode=cv2.BORDER_REPLICATE)
              for index in range(18)]
    enhancer = LowLightEnhancer()
    for _ in range(4):
        detector.annotate(dim.copy())  # Warm up the model before measuring.
    stats = {}
    for mode in ('off', 'on', 'auto'):
        enhancer.set_mode(mode)
        session = TrackingSession()
        entries, enhancement_times, total_times = [], [], []
        original_update = session.update

        def record_update(result, features=None):
            tracked = original_update(result, features=features)
            entries.append([(int(box.cls.item()),
                             int(box.id.item()) if box.is_track else None,
                             float(box.conf.item())) for box in tracked.boxes])
            return tracked

        # Observe the real tracker's output; do not replace its association logic.
        session.update = record_update
        try:
            for frame in frames:
                start = perf_counter()
                processed = enhancer.apply(frame.copy())
                enhancement_times.append(perf_counter() - start)
                detector.annotate(processed, tracker=session)
                total_times.append(perf_counter() - start)
            scored = entries[3:]
            confidence = [score for objects in scored for _, _, score in objects]
            stable = {(cls, identity) for cls, identity, _ in scored[0] if identity is not None}
            for objects in scored:
                stable &= {(cls, identity) for cls, identity, _ in objects}
            stats[mode] = {
                'processing_fps': round(1 / float(np.median(total_times[3:])), 2),
                'enhancement_ms': round(float(np.median(enhancement_times[3:])) * 1000, 2),
                'mean_confidence': round(float(np.mean(confidence)), 3),
                'mean_detections': round(float(np.mean([len(rows) for rows in scored])), 2),
                'stable_tracks': len(stable),
                'mean_brightness': round(float(enhancer.apply(dim.copy()).mean()), 1),
                'final_enhancement': enhancer.status()['low_light'],
            }
        finally:
            session.close()

    # Verify existing labels/IDs survive OFF -> ON -> OFF in one session.
    session = TrackingSession()
    observed = []
    try:
        for index, frame in enumerate(frames[:12]):
            enhancer.set_enabled(4 <= index < 8)
            with patch('yolo_detector.cv2.putText', wraps=cv2.putText) as draw:
                detector.annotate(enhancer.apply(frame.copy()), tracker=session)
                labels = [call.args[1] for call in draw.call_args_list]
                observed.append({label.split(' - ')[0] for label in labels})
        assert all(any(label.startswith('Person ID ') for label in rows) for rows in observed), observed
        assert all(any(label.startswith('Bus ID ') for label in rows) for rows in observed), observed
        assert len(set.intersection(*observed)) >= 3, observed
        stats['toggle_stable_labels'] = sorted(set.intersection(*observed))
    finally:
        session.close()

    # Real YOLO + tracker while Auto changes its decision on dark/bright frames.
    enhancer.set_mode('auto')
    enhancer.reset_scene()
    session = TrackingSession()
    observed, states = [], []
    try:
        for frame in [dim] * 6 + [image] * 6 + [dim] * 6:
            with patch('yolo_detector.cv2.putText', wraps=cv2.putText) as draw:
                detector.annotate(enhancer.apply(frame.copy()), tracker=session)
                observed.append({call.args[1].split(' - ')[0] for call in draw.call_args_list})
            states.append(enhancer.status()['low_light'])
        assert states[2:6] == ['active'] * 4, states
        assert states[8:12] == ['not_required'] * 4, states
        assert states[14:] == ['active'] * 4, states
        stable = set.intersection(*observed)
        assert any(label.startswith('Person ID ') for label in stable), observed
        assert any(label.startswith('Bus ID ') for label in stable), observed
        stats['auto_scene_changes'] = states
        stats['auto_stable_labels'] = sorted(stable)
    finally:
        session.close()
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
