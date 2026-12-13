"""Small, stream-local original-frame buffer. No inference or file writes here."""
from collections import deque
import logging
from math import isfinite
from time import monotonic

import cv2

from detection_utils import detection_values, tracking_id

from performance_config import EVIDENCE_BUFFER_FRAMES, EVIDENCE_MAX_AGE

LOGGER = logging.getLogger(__name__)


class EvidenceFrameBuffer:
    def __init__(self):
        self.frames = deque(maxlen=EVIDENCE_BUFFER_FRAMES)
        self.context = None
        self.last_score = None

    def clear(self):
        self.frames.clear()
        self.context = None

    def remember(self, frame, result, revision):
        """Buffer only fresh inference frames with their own observed person IDs."""
        try:
            context = (revision, frame.shape[:2], result.orig_shape)
            if context != self.context:
                self.clear()
                self.context = context
            height, width = result.orig_shape
            people = {}
            for box in result.boxes:
                values = detection_values(box)
                identity = tracking_id(box)
                if values is None or values[0] != 0 or identity is None:
                    continue
                _, (x1, y1, x2, y2), confidence = values
                if (x2 <= x1 or y2 <= y1 or x2 <= 0 or y2 <= 0
                        or x1 >= width or y1 >= height):
                    continue
                people[identity] = dict(
                    box=(x1 / width, y1 / height, x2 / width, y2 / height),
                    confidence=confidence)
            # Keep empty observations too: absence must break candidate continuity.
            self.frames.append(dict(frame=frame.copy(), people=people, at=monotonic()))
        except Exception as error:
            self.clear()  # Never select old evidence after a failed observation.
            LOGGER.warning('Evidence buffer unavailable; trigger frame will be used: %s', error)

    @staticmethod
    def sharpness(frame, person):
        """Score the subject, not a sharp background or the drawn text/boxes."""
        height, width = frame.shape[:2]
        left, top, right, bottom = person['box']
        crop = frame[max(0, min(height, int(top * height))):max(0, min(height, int(bottom * height))),
                     max(0, min(width, int(left * width))):max(0, min(width, int(right * width)))]
        if crop.size == 0:
            raise ValueError('Empty subject crop')
        # Use the same small scoring size for comparable, inexpensive measurements.
        sample = cv2.resize(crop, (128, 192), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(sample, cv2.COLOR_BGR2GRAY)
        score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if not isfinite(score):
            raise ValueError('Invalid sharpness score')
        return score

    def select(self, event, zone):
        """Prefer recent sharp evidence of this ID in the same continuous visit."""
        self.last_score = None
        try:
            if not self.frames:
                return None
            latest = self.frames[-1]
            if monotonic() - latest['at'] > EVIDENCE_MAX_AGE:
                return None
            candidates = []
            for entry in reversed(self.frames):
                if latest['at'] - entry['at'] > EVIDENCE_MAX_AGE:
                    break
                person = entry['people'].get(event['person_id'])
                if person is None:
                    break  # Do not bridge a disappearance / earlier visit with the same ID.
                if event['event_type'] in ('Intrusion', 'Loitering'):
                    if zone is None:
                        break
                    x1, _, x2, y2 = person['box']
                    left, top, right, bottom = zone
                    if not (left <= (x1 + x2) / 2 <= right and top <= y2 <= bottom):
                        break
                candidates.append((self.sharpness(entry['frame'], person), entry, person))
            if not candidates:
                return None
            # Reverse order above makes equal scores prefer the trigger frame.
            score, selected, person = max(candidates, key=lambda item: item[0])
            image = selected['frame'].copy()  # Evidence must never receive Live View overlays.
            self.last_score = score
            return image
        except Exception as error:
            LOGGER.warning('Evidence selection failed; trigger frame will be used: %s', error)
            return None

