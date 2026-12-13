"""Run manually to identify ONE OpenCV camera index; no Flask, AI, or database."""

import argparse
import sys

import cv2


def main():
    parser = argparse.ArgumentParser(description='Preview one camera index, then release it on exit.')
    parser.add_argument('--index', type=int, required=True, help='OpenCV camera index to test (0, 1, 2, ...).')
    args = parser.parse_args()
    if args.index < 0:
        parser.error('--index must be zero or a positive integer')
    capture = None
    window = f'VisionGuard camera index {args.index} - Q or Escape to close'
    window_opened = False
    try:
        print(f'Opening camera index {args.index}. Stop VisionGuard/other camera apps first.', flush=True)
        capture = cv2.VideoCapture(args.index)
        if not capture.isOpened():
            print('Camera unavailable. Try another index or check the USB cable and macOS camera permission.')
            return 1
        ok, frame = capture.read()
        if not ok or frame is None:
            print('Camera opened but delivered no image. Try another index or reconnect the webcam.')
            return 1
        print(f'Image received: {frame.shape[1]} x {frame.shape[0]}.', flush=True)
        print('Cover the USB camera lens briefly to identify it. Press Q or Escape in the preview to release it.', flush=True)
        while ok and frame is not None:
            cv2.imshow(window, frame)
            window_opened = True
            if cv2.waitKey(30) & 0xFF in (ord('q'), ord('Q'), 27):
                break
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
            ok, frame = capture.read()
        return 0
    except KeyboardInterrupt:
        return 0
    except cv2.error as error:
        print(f'OpenCV could not preview this camera: {error}', file=sys.stderr)
        return 1
    finally:
        if capture is not None:
            capture.release()
        if window_opened:
            try:
                cv2.destroyAllWindows()
            except cv2.error:
                pass
        print('Camera released.', flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
