"""Per-photo measurements for culling. Runs fully on this PC - no internet, no AI tokens.

- Sharpness: Laplacian variance on 8x8 tiles; the 90th percentile tile = how sharp the in-focus area is.
- Face sharpness: the same test on each face, scaled to 256 px and contrast-normalised, so dark faces
  aren't mistaken for blurry ones.
- Exposure: mean brightness and the share of clipped highlights / shadows.
- Faces, eyes, smile: MediaPipe face detection + face mesh (models ship inside the pip package).
  Eye openness uses the eye aspect ratio (EAR); profile faces that give unreliable readings are skipped.
- Duplicates: a 64-bit difference hash (dHash) for near-identical frames.

If MediaPipe isn't installed (e.g. Python 3.13), face checks are skipped and everything else still works.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import asdict, dataclass

import numpy as np

log = logging.getLogger("bcp.ai")

ANALYSIS_SIZE = 1600
VERSION = 1

# eye landmark indices in the 468-point face mesh: corner, top, top, corner, bottom, bottom
_LEFT_EYE = [33, 160, 158, 133, 153, 144]
_RIGHT_EYE = [362, 385, 387, 263, 373, 380]
EYE_CLOSED_EAR = 0.19      # mean of both eyes below this = closed
EYE_RELIABLE_MAX = 0.6     # readings above this come from turned/profile faces - ignored


@dataclass
class FaceInfo:
    width_frac: float        # face width as a share of the photo width
    sharpness: float
    ear: float | None        # mean eye aspect ratio, None if not measurable
    closed: bool
    smile: float | None


@dataclass
class Metrics:
    sharpness: float
    face_sharpness: float | None
    brightness: float
    clipped_high: float
    clipped_low: float
    faces: int
    eyes_checked: int
    eyes_closed: int
    smile: float | None
    dhash: str

    def to_row(self) -> dict:
        d = asdict(self)
        d["version"] = VERSION
        return d


# ---------------------------------------------------------------- face models (one set per thread)
_tls = threading.local()
_mp_ok: bool | None = None


def faces_available() -> bool:
    global _mp_ok
    if _mp_ok is None:
        try:
            import mediapipe as mp

            _mp_ok = hasattr(mp, "solutions")
        except Exception:
            _mp_ok = False
        if not _mp_ok:
            log.warning("MediaPipe face models not available - face and eye checks are off")
    return _mp_ok


def _models():
    if not hasattr(_tls, "fd"):
        import mediapipe as mp

        _tls.fd = mp.solutions.face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.5)
        _tls.fm = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1,
                                                  refine_landmarks=True, min_detection_confidence=0.3)
    return _tls.fd, _tls.fm


# ---------------------------------------------------------------- measurements
def _gray(rgb: np.ndarray) -> np.ndarray:
    import cv2

    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def lap_var(gray: np.ndarray) -> float:
    import cv2

    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def tile_sharpness(gray: np.ndarray, n: int = 8) -> float:
    """Sharpness of the best-focused area: 90th percentile of per-tile Laplacian variance."""
    h, w = gray.shape
    vals = [lap_var(gray[i * h // n:(i + 1) * h // n, j * w // n:(j + 1) * w // n]) for i in range(n) for j in range(n)]
    return float(np.percentile(vals, 90))


def normalised_sharpness(gray: np.ndarray) -> float:
    """Laplacian variance after stretching contrast to a fixed spread, so exposure doesn't change the answer."""
    import cv2

    g = gray.astype(np.float32)
    sd = g.std()
    if sd < 1:
        return 0.0
    g = (g - g.mean()) * (48.0 / sd) + 128.0
    return float(cv2.Laplacian(np.clip(g, 0, 255).astype(np.uint8), cv2.CV_64F).var())


def dhash(gray: np.ndarray) -> str:
    import cv2

    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _ear(pts: np.ndarray, idx: list[int]) -> float:
    p = pts[idx]
    d = np.linalg.norm
    return float((d(p[1] - p[5]) + d(p[2] - p[4])) / (2 * d(p[0] - p[3]) + 1e-6))


def analyse_faces(rgb: np.ndarray) -> list[FaceInfo]:
    import cv2

    fd, fm = _models()
    H, W = rgb.shape[:2]
    res = fd.process(rgb)
    out: list[FaceInfo] = []
    for det in (res.detections or [])[:12]:
        b = det.location_data.relative_bounding_box
        x, y, w, h = int(b.xmin * W), int(b.ymin * H), int(b.width * W), int(b.height * H)
        if w < 32:  # too small to judge
            continue
        pad = int(0.35 * w)
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(W, x + w + pad), min(H, y + h + pad)
        crop = np.ascontiguousarray(rgb[y0:y1, x0:x1])
        if crop.size == 0:
            continue
        g = _gray(cv2.resize(crop, (256, max(1, int(256 * crop.shape[0] / crop.shape[1])))))
        sharp = normalised_sharpness(g)
        ear = smile = None
        closed = False
        m = fm.process(crop)
        if m.multi_face_landmarks:
            ch, cw = crop.shape[:2]
            pts = np.array([[p.x * cw, p.y * ch] for p in m.multi_face_landmarks[0].landmark])
            l, r = _ear(pts, _LEFT_EYE), _ear(pts, _RIGHT_EYE)
            if 0.04 < l < EYE_RELIABLE_MAX and 0.04 < r < EYE_RELIABLE_MAX:
                ear = (l + r) / 2
                # both eyes shut, or (turned face) the near eye clearly shut and the far one unclear
                closed = (ear < EYE_CLOSED_EAR and max(l, r) < 0.24) or (min(l, r) < 0.12 and max(l, r) < 0.32)
            iod = np.linalg.norm(pts[33] - pts[263])
            if iod > 1:
                smile = float(np.linalg.norm(pts[61] - pts[291]) / iod)
        out.append(FaceInfo(w / W, sharp, ear, closed, smile))
    return out


def analyse(rgb: np.ndarray, with_faces: bool | None = None) -> Metrics:
    """`rgb`: upright uint8 image, long edge about ANALYSIS_SIZE."""
    gray = _gray(rgb)
    faces: list[FaceInfo] = []
    if (faces_available() if with_faces is None else with_faces):
        try:
            faces = analyse_faces(rgb)
        except Exception as e:
            log.warning("Face analysis failed: %s", e)
    main = [f for f in faces if f.width_frac >= 0.5 * max((x.width_frac for x in faces), default=0)]
    checked = [f for f in faces if f.ear is not None]
    smiles = [f.smile for f in main if f.smile is not None]
    return Metrics(
        sharpness=tile_sharpness(gray),
        face_sharpness=max((f.sharpness for f in main), default=None),
        brightness=float(gray.mean() / 255.0),
        clipped_high=float((gray >= 250).mean()),
        clipped_low=float((gray <= 5).mean()),
        faces=len(faces),
        eyes_checked=len(checked),
        eyes_closed=sum(f.closed for f in faces),
        smile=float(np.mean(smiles)) if smiles else None,
        dhash=dhash(gray),
    )


def analyse_file(path: str, orientation: int = 1) -> Metrics:
    from bcp_studio.core.previews import open_full

    im = open_full(path, orientation, ANALYSIS_SIZE)
    return analyse(np.asarray(im))
