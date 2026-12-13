"""Event-only JPEG evidence; no camera capture, inference, or database ownership."""
from datetime import datetime
import logging
import os
from pathlib import Path
import re
from uuid import UUID
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

import cv2
from performance_config import EVIDENCE_JPEG_QUALITY

LOGGER = logging.getLogger(__name__)
EVENT_NAMES = {'Intrusion': 'intrusion', 'Loitering': 'loitering',
               'Unusual Movement': 'unusual_movement'}
FILENAME = re.compile(r'(intrusion|loitering|unusual_movement)_\d{8}_\d{6}_track\d+_[0-9a-f]{32}\.jpg\Z')
ENHANCED_FILENAME = re.compile(FILENAME.pattern.replace(r'\.jpg', r'_enhanced\.jpg'))


class SnapshotStore:
    def __init__(self, static_folder, timezone='Asia/Kuala_Lumpur', quality=EVIDENCE_JPEG_QUALITY):
        self.folder = Path(static_folder) / 'event_snapshots'
        self.timezone = ZoneInfo(timezone)
        self.quality = quality

    def resolve(self, reference):
        return self._resolve(reference)

    def _resolve(self, reference, require_original=True):
        """Only our generated filenames inside the evidence folder are allowed."""
        if not isinstance(reference, str) or not reference.startswith('event_snapshots/'):
            return None
        name = reference[len('event_snapshots/'):]
        if not (FILENAME.fullmatch(name) or ENHANCED_FILENAME.fullmatch(name)):
            return None
        if require_original and ENHANCED_FILENAME.fullmatch(name) and self.resolve(reference.replace('_enhanced.jpg', '.jpg')) is None:
            return None
        try:
            path = self.folder / name
            if (self.folder.is_symlink() or path.is_symlink()
                    or path.resolve().parent != self.folder.resolve() or not path.is_file()):
                return None
            return path
        except (OSError, ValueError):
            return None

    def capture(self, frame, event, replace=False):
        """Save clean selected pixels; annotations belong only to Live View."""
        created = None
        try:
            if frame is None or frame.size == 0:
                return None
            category = EVENT_NAMES[event['event_type']]
            identity = UUID(str(event['event_id'])).hex
            track_id = int(event['person_id'])
            if track_id < 0:
                raise ValueError('Invalid tracking ID')
            moment = datetime.fromisoformat(event['timestamp'])
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=self.timezone)
            name = f"{category}_{moment.astimezone(self.timezone):%Y%m%d_%H%M%S}_track{track_id}_{identity}.jpg"
            reference = 'event_snapshots/' + name
            if self.resolve(reference) is not None and not replace:
                return reference  # A repeated save of this event never creates another image.
            if self.folder.is_symlink():
                raise OSError('Evidence folder must not be a symbolic link')
            self.folder.mkdir(parents=True, exist_ok=True)
            # Preserve the selected source resolution; preview compression is separate.
            ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
            if not ok:
                raise OSError('OpenCV could not encode evidence JPEG')
            path = self.folder / name
            if replace and self.resolve(reference) is not None:
                # Replace the one primary image atomically; readers see a complete JPEG.
                with NamedTemporaryFile(dir=self.folder, prefix='.evidence-', suffix='.tmp', delete=False) as output:
                    created = Path(output.name)
                    output.write(encoded.tobytes())
                os.replace(created, path)
                created = None
                self.create_enhanced(reference)
                return reference
            try:
                with path.open('xb') as output:
                    created = path
                    output.write(encoded.tobytes())
            except FileExistsError:
                return reference if self.resolve(reference) else None
            self.create_enhanced(reference)
            return reference
        except Exception as error:
            LOGGER.warning('Evidence capture failed; event will still be saved: %s', error)
            if created is not None:
                try:
                    created.unlink(missing_ok=True)
                except OSError as cleanup_error:
                    LOGGER.warning('Could not remove incomplete evidence file: %s', cleanup_error)
            return None

    def belongs_to(self, reference, event_id):
        """Require both an approved path and the owning incident UUID filename."""
        try:
            identity = UUID(str(event_id)).hex
            path = self.resolve(reference)
            if path is None and isinstance(reference, str) and FILENAME.fullmatch(Path(reference).name):
                # Cleanup may own an orphaned derivative; retrieval still requires original.
                path = self._resolve(reference[:-4] + '_enhanced.jpg', require_original=False)
            return path is not None and (path.name.endswith('_' + identity + '.jpg')
                                         or path.name.endswith('_' + identity + '_enhanced.jpg'))
        except (ValueError, TypeError, AttributeError):
            return False

    def remove(self, reference):
        """Caller must first verify that no database or retry record references it."""
        path = self.resolve(reference)
        derivative = None
        if isinstance(reference, str) and FILENAME.fullmatch(Path(reference).name):
            derivative = self._resolve(reference[:-4] + '_enhanced.jpg', require_original=False)
        if path is not None or derivative is not None:
            try:
                if derivative is not None:
                    derivative.unlink(missing_ok=True)
                if path is not None:
                    path.unlink(missing_ok=True)
            except OSError as error:
                LOGGER.warning('Could not remove unreferenced evidence: %s', error)

    def enhanced(self, reference):
        """A derivative is valid only while its safe authoritative original exists."""
        original = self.resolve(reference)
        if original is None or not FILENAME.fullmatch(original.name):
            return None
        return self.resolve(reference[:-4] + '_enhanced.jpg')

    def create_enhanced(self, reference):
        """Event-only generation from the saved JPEG, never from preview/candidates."""
        temporary = None
        try:
            original = self.resolve(reference)
            if original is None or not FILENAME.fullmatch(original.name):
                return None
            from evidence_enhancement import enhance
            image = cv2.imread(str(original))
            if image is None:
                return None
            enhanced, _ = enhance(image)
            name = reference[:-4] + '_enhanced.jpg'
            path = self.folder / Path(name).name
            if path.is_symlink():
                raise OSError('Enhanced evidence must not be a symbolic link')
            if enhanced is None:
                # A better real camera frame may have replaced the primary JPEG.
                # Do not leave an enhanced copy of the previous frame behind.
                previous = self.enhanced(reference)
                if previous is not None:
                    previous.unlink(missing_ok=True)
                return None
            ok, encoded = cv2.imencode('.jpg', enhanced, [cv2.IMWRITE_JPEG_QUALITY, self.quality])
            if not ok:
                raise OSError('Enhanced JPEG encoding failed')
            with NamedTemporaryFile(dir=self.folder, prefix='.enhanced-', suffix='.tmp', delete=False) as output:
                temporary = Path(output.name)
                output.write(encoded.tobytes())
            os.replace(temporary, path)
            temporary = None
            return name
        except Exception:
            LOGGER.warning('Optional evidence enhancement unavailable; original is unchanged.')
            # Never serve a stale derivative after a primary real-frame replacement.
            previous = self.enhanced(reference)
            if previous is not None:
                try:
                    previous.unlink(missing_ok=True)
                except OSError:
                    pass
            return None
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    LOGGER.warning('Could not remove temporary enhanced JPEG.')
