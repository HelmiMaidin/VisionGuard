"""CPU processing-only comparison on translated fixture frames; no camera claims.

Run: .venv/bin/python tools/benchmark_tracking.py
The ByteTrack adapter is only a benchmark baseline, never the application's tracker.
"""
import json
from pathlib import Path
import sys
from time import perf_counter
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import ASSETS
from app import detector
from tracker import TrackingSession, load_config


class ByteTrackBaseline:
    requires_reid = False
    started = False
    error = None

    def __init__(self):
        self.tracker = BYTETracker(SimpleNamespace(**load_config()))

    def update(self, result, features=None):
        rows = self.tracker.update(result.boxes.cpu().numpy(), result.orig_img)
        self.started = True
        if len(rows):
            output = result[rows[:, -1].astype(int)]
            output.update(boxes=rows[:, :-1])
            return output
        return result


def main():
    base = cv2.resize(cv2.imread(str(ASSETS / 'bus.jpg')), (608, 800))
    frames = [cv2.warpAffine(base, np.float32([[1, 0, index*.5], [0, 1, 0]]),
                            (608, 800), borderMode=cv2.BORDER_REPLICATE) for index in range(20)]
    for _ in range(4):
        detector.annotate(base.copy())
    timings = {'ByteTrack': [], 'BoT-SORT+ReID': []}
    for name in ('ByteTrack', 'BoT-SORT+ReID', 'BoT-SORT+ReID', 'ByteTrack'):
        session = ByteTrackBaseline() if name == 'ByteTrack' else TrackingSession()
        for index, frame in enumerate(frames):
            start = perf_counter()
            detector.annotate(frame.copy(), tracker=session)
            elapsed = perf_counter() - start
            if index >= 3:
                timings[name].append(elapsed)
        if name != 'ByteTrack':
            assert session.reid_seen and session.reid_feature_count > 0, session.reid_message
            session.close()
    results = {name: {'median_ms': round(float(np.median(values))*1000, 2),
                      'processing_fps': round(1/float(np.median(values)), 2)} for name, values in timings.items()}
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
