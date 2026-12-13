"""Pretrained YOLOv8 detection, native appearance features, and annotations."""

import logging
import os
import faulthandler
from pathlib import Path
from threading import RLock
from time import monotonic

from detection_utils import detection_values, tracking_id

from performance_config import AI_FRAME_SKIP, CACHED_BOX_MAX_AGE, STARTUP_DIAGNOSTICS

import cv2
import numpy as np

LOGGER = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent
# Keep library settings/caches beside the project, outside committed source.
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".runtime" / "ultralytics"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime" / "matplotlib"))

# COCO class IDs used by the pretrained YOLOv8 detection model.
ALLOWED_CLASSES = {0: "Person", 2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}


def copy_cpu_array(data):
    """YOLO returns tensors; BoT-SORT can replace boxes with NumPy arrays.

    Keep a detached CPU copy in one consistent format for display-frame reuse.
    """
    if hasattr(data, 'detach'):
        data = data.detach().cpu().numpy()
    return np.asarray(data).copy()


class DetectionUnavailable(Exception):
    """A readable failure that the Flask routes can return to the viewer."""


class YoloDetector:
    def __init__(self, model_path, confidence, image_size=640, settings_provider=None):
        self.model_path = Path(model_path)
        self._confidence = confidence
        self.settings_provider = settings_provider
        self.image_size = image_size
        self._model = None
        self._lock = RLock()
        self._error = None
        self._streams = 0
        self._feature_hook = None
        self._capture_features = False
        self._feature_error = None
        self._warmed_up = False

    @property
    def confidence(self):
        return (self.settings_provider()["detection_confidence"]
                if self.settings_provider is not None else self._confidence)

    def prepare(self):
        """Load once; app.py preloads on the main thread, requests reuse it.

        Keep the lazy fallback for imported-app entry points. A failed preload
        raises DetectionUnavailable so Flask can still serve its dashboard.
        """
        with self._lock:
            if self._model is not None:
                return
            # Optional development diagnosis; disabled for normal operation.
            traceback_armed = False
            try:
                if not self.model_path.is_file():
                    raise FileNotFoundError(
                        "Pretrained weights are missing. Place yolov8n.pt in models/ "
                        "and press Start Video again. See README for the download command."
                    )
                print("[VisionGuard YOLO] Local weights found; importing Ultralytics / PyTorch", flush=True)
                try:
                    if STARTUP_DIAGNOSTICS:
                        faulthandler.dump_traceback_later(30, repeat=False)
                        traceback_armed = True
                except (RuntimeError, OSError, ValueError):
                    print("[VisionGuard YOLO] Automatic traceback unavailable; stage messages remain enabled", flush=True)
                from ultralytics import YOLO

                print("[VisionGuard YOLO] Ultralytics import finished; loading local yolov8n.pt", flush=True)
                self._model = YOLO(str(self.model_path), task="detect")
                print("[VisionGuard YOLO] Weights loaded; attaching native ReID feature hook", flush=True)
                self._enable_native_features()
                print("[VisionGuard YOLO] Model preparation finished", flush=True)
                self._error = None
            except ImportError as error:
                self._model = None
                self._error = (
                    f"YOLOv8 dependencies are unavailable ({error}). "
                    "Activate the project virtual environment and run "
                    "pip install ultralytics, or pip install -r requirements.txt."
                )
                raise DetectionUnavailable(self._error) from error
            except Exception as error:
                self._model = None
                self._error = f"YOLOv8 model could not load: {error}"
                raise DetectionUnavailable(self._error) from error
            finally:
                if traceback_armed:
                    faulthandler.cancel_dump_traceback_later()

    def warmup(self):
        """Prepare the lazy CPU predictor once BEFORE opening a real camera.

        The blank image is not recorded, tracked, or sent to behaviour monitoring.
        It uses exactly the live model/classes/confidence/CPU settings.
        """
        with self._lock:
            if self._warmed_up:
                return
            self.prepare()
            traceback_armed = False
            try:
                try:
                    if STARTUP_DIAGNOSTICS:
                        faulthandler.dump_traceback_later(30, repeat=False)
                        traceback_armed = True
                except (RuntimeError, OSError, ValueError):
                    LOGGER.debug('Warm-up traceback diagnostics unavailable', exc_info=True)
                print("[VisionGuard YOLO] Warming CPU predictor with one blank image (no camera/records)", flush=True)
                self._capture_features = False
                self._model.predict(
                    source=np.zeros((self.image_size, self.image_size, 3), dtype=np.uint8),
                    classes=list(ALLOWED_CLASSES), conf=self.confidence,
                    imgsz=self.image_size, device="cpu", verbose=False, save=False,
                )
                self._warmed_up = True
                self._error = None
                print("[VisionGuard YOLO] CPU predictor warm-up finished", flush=True)
            except Exception as error:
                self._error = f"YOLO predictor initialization failed: {error}"
                raise DetectionUnavailable(self._error) from error
            finally:
                self._capture_features = False
                if self._model.predictor is not None:
                    self._model.predictor._feats = None
                if traceback_armed:
                    faulthandler.cancel_dump_traceback_later()

    def _enable_native_features(self):
        """Same Detect-input features used by Ultralytics' model:auto tracking.

        Attach once to the shared model. Ultralytics' own DetectionPredictor
        performs per-object feature pooling and NMS-index alignment.
        """
        try:
            from ultralytics.nn.modules.head import Detect

            head = self._model.model.model[-1]
            if not isinstance(head, Detect) or getattr(head, 'end2end', False):
                raise ValueError('This detector does not expose compatible native ReID features.')

            def capture(module, inputs):
                predictor = self._model.predictor
                if predictor is not None:
                    predictor._feats = list(inputs[0]) if self._capture_features else None

            self._feature_hook = head.register_forward_pre_hook(capture)
        except Exception as error:
            self._feature_error = f'Native ReID unavailable: {error}'

    def annotate(self, frame, tracker=None, behaviour=None, detection_recorder=None, frame_state=None,
                 evidence_frame=None):
        """Predict allowed classes and draw boxes, labels, and percentages."""
        with self._lock:  # One shared model; serialize inference across viewers.
            self.prepare()
            clean_frame = None
            try:
                # This small cache belongs to ONE stream, never to the shared model.
                state = frame_state if frame_state is not None else {}
                number = state.get('number', 0)
                state['number'] = number + 1
                confidence_threshold = self.confidence
                revision = (behaviour.manager.revision if behaviour is not None else None, confidence_threshold)
                fresh = (number % max(1, AI_FRAME_SKIP) == 0
                         or state.get('shape') != frame.shape[:2]
                         or state.get('revision') != revision
                         or monotonic() - state.get('at', float('-inf')) > CACHED_BOX_MAX_AGE)
                if fresh:
                    self._capture_features = tracker is not None and getattr(tracker, 'requires_reid', True) and self._feature_hook is not None
                    try:
                        result = self._model.predict(
                            source=frame, classes=list(ALLOWED_CLASSES),
                            conf=confidence_threshold, imgsz=self.image_size,
                            device="cpu", verbose=False, save=False,
                        )[0]
                        features = getattr(result, 'feats', None) if self._capture_features else None
                        if features is not None:
                            features = copy_cpu_array(features)
                    finally:
                        self._capture_features = False
                        if self._model.predictor is not None:
                            self._model.predictor._feats = None  # release feature maps between frames
                    # Enforce the configured cutoff and class list before tracking.
                    allowed = result.boxes.cls == -1
                    for class_id in ALLOWED_CLASSES:
                        allowed |= result.boxes.cls == class_id
                    keep = allowed & (result.boxes.conf >= confidence_threshold)
                    # Results slicing drops custom .feats: align them explicitly first.
                    if features is not None:
                        mask = keep.cpu().numpy() if hasattr(keep, 'cpu') else keep
                        features = features[mask]
                    result = result[keep]
                    if tracker is not None:
                        result = tracker.update(result, features=features)
                        if self._feature_error and len(result.boxes):
                            tracker.reid_message = self._feature_error + '. Motion tracking continues.'
                    # Keep CPU box coordinates only, not images, feature maps, or graphs.
                    if frame_state is not None:
                        state.update(boxes=copy_cpu_array(result.boxes.data),
                                     factory=type(result), names=result.names,
                                     shape=frame.shape[:2], at=monotonic(), revision=revision)
                else:
                    result = state['factory'](orig_img=frame, path='', names=state['names'],
                                              boxes=state['boxes'].copy())
                intruders = set()
                if fresh and detection_recorder is not None:
                    try:
                        detection_recorder.record(result)
                    except Exception as error:
                        LOGGER.warning('Detection storage failed; video continues: %s', error)
                if behaviour is not None:
                    if fresh:
                        # Only fresh tracking observations can prove the subject is present.
                        # Source pixels stay separate from reduced/annotated preview pixels.
                        clean_frame = (evidence_frame if evidence_frame is not None else frame).copy()
                        behaviour.remember_evidence_frame(clean_frame, result)
                        frame, intruders = behaviour.annotate(
                            frame, result, tracking_available=tracker is not None and tracker.started and not tracker.error)
                    else:
                        # Display-only reuse must not invent movement or repeat events.
                        frame, intruders = behaviour.draw_cached(frame)
                pending_labels = []
                label_regions = [(0, 0, frame.shape[1], behaviour.banner_height())] if behaviour is not None and behaviour.banner_height() else []
                for box in result.boxes:
                    values = detection_values(box)
                    if values is None or values[0] not in ALLOWED_CLASSES:
                        continue
                    class_id, bounds, confidence = values
                    x1, y1, x2, y2 = map(int, bounds)
                    track_id = tracking_id(box)
                    identity = f" ID {track_id}" if track_id is not None else ""
                    label = f"{ALLOWED_CLASSES[class_id]}{identity} - {confidence:.0%}"
                    dwell = behaviour.dwell_for(track_id) if behaviour is not None and class_id == 0 else None
                    if dwell is not None:
                        label += f" | Dwell: {dwell['dwell_seconds']:.1f}s"
                    color = (75, 75, 245) if class_id == 0 and track_id in intruders else (197, 218, 83)
                    if dwell is not None and dwell['loitering']:
                        color = (40, 190, 255)
                    movement = behaviour.movement_for(track_id) if behaviour is not None and class_id == 0 else None
                    if movement is not None and movement['unusual']:
                        label += ' | FAST'
                    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                    pending_labels.append((x1, y1, label, color))
                # Draw labels last and stagger overlapping tags vertically.
                for x1, y1, label, color in pending_labels:
                    (width, height), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                    text_x = max(0, min(x1, frame.shape[1] - width - 8))
                    text_y = max(height + 5, min(y1 - 6, frame.shape[0] - baseline - 1))
                    step = height + baseline + 8
                    for offset in (0, -1, 1, -2, 2, -3, 3):
                        candidate_y = max(height + 5, min(text_y + offset * step, frame.shape[0] - baseline - 1))
                        region = (text_x, candidate_y - height - 4, text_x + width + 6, candidate_y + baseline)
                        if not any(region[0] < other[2] and region[2] > other[0] and
                                   region[1] < other[3] and region[3] > other[1] for other in label_regions):
                            text_y = candidate_y
                            break
                    label_regions.append((text_x, text_y - height - 4, text_x + width + 6, text_y + baseline))
                    cv2.rectangle(frame, (text_x, text_y - height - 4),
                                  (text_x + width + 6, text_y + baseline), color, -1)
                    cv2.putText(frame, label, (text_x + 3, text_y),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (15, 25, 30), 2, cv2.LINE_AA)
                if fresh and behaviour is not None:
                    behaviour.finish_frame(clean_frame)  # Live View keeps frame; evidence uses clean pixels.
                self._error = None
                return frame
            except Exception as error:
                if behaviour is not None:
                    try:
                        behaviour.finish_frame(clean_frame)  # Never use partly annotated pixels.
                    except Exception:
                        LOGGER.exception('Evidence cleanup failed after a detection error')
                self._error = f"YOLOv8 detection failed: {error}"
                raise DetectionUnavailable(self._error) from error

    def stream_started(self):
        with self._lock:
            self._streams += 1

    def stream_stopped(self):
        with self._lock:
            self._streams = max(0, self._streams - 1)

    def status(self):
        # Read scalar status without waiting behind CPU inference/model loading.
        # A concurrent read may briefly report the immediately preceding state.
        state = "error" if self._error else "active" if self._streams else "ready" if self._model is not None else "not_started"
        return dict(ai=state, ai_message=self._error, model="YOLOv8n",
                    video_status="running" if self._streams else "stopped")
