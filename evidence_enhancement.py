"""Conservative OpenCV-only evidence derivative; never reconstructs lost detail."""
import cv2
import numpy as np

# Heuristics on a comparable maximum-960-pixel grayscale image, not a blur diagnosis.
SHARP_THRESHOLD = 120.0
SEVERE_BLUR_THRESHOLD = 8.0
SCORE_WIDTH = 960
SHARPEN_AMOUNT = 0.55
MAX_DETAIL_GAIN = 10.0


def sharpness(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if gray.shape[1] > SCORE_WIDTH:
        gray = cv2.resize(gray, (SCORE_WIDTH, max(1, round(gray.shape[0] * SCORE_WIDTH / gray.shape[1]))),
                          interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def enhance(image):
    """Return (optional derivative, assessment); input pixels are never modified."""
    score = sharpness(image)
    if score >= SHARP_THRESHOLD:
        return None, 'Already sufficiently sharp; original evidence retained.'
    if score < SEVERE_BLUR_THRESHOLD:
        return None, 'Very low detail or severe blur: missing information cannot reliably be recovered.'
    # Blend a small lightness-only CLAHE change, then limit high-frequency gain.
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab)
    contrast = cv2.createCLAHE(clipLimit=1.3, tileGridSize=(8, 8)).apply(light)
    light = cv2.addWeighted(light, 0.90, contrast, 0.10, 0)
    smooth = cv2.GaussianBlur(light, (0, 0), 1.0)
    detail = np.clip((light.astype(np.float32) - smooth) * SHARPEN_AMOUNT,
                     -MAX_DETAIL_GAIN, MAX_DETAIL_GAIN)
    light = np.clip(light.astype(np.float32) + detail, 0, 255).astype(np.uint8)
    return cv2.cvtColor(cv2.merge((light, a, b)), cv2.COLOR_LAB2BGR), 'Enhanced viewing copy; original is authoritative. Missing detail is not reconstructed.'
