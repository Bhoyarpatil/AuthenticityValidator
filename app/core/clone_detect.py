"""Duplicate-graphic (copy-move) detection that tolerates re-compression and ignores legitimate repetition.

Why not block hashing: byte-identical block matching (a) fires on any repeated table border / blank form row /
letterhead logo, and (b) misses a pasted seal as soon as the file is saved as JPEG. This detector works on whole
graphic elements instead:

1. Build an ink mask, merge strokes into blobs, keep only compact, seal/logo/stamp-sized blobs (text lines and
   table rules are wide/thin or huge and are excluded).
2. Compare blobs by shape (normalised mask correlation, tolerant of noise and JPEG artefacts).
3. A shape that occurs EXACTLY TWICE is a duplicated-element candidate. A shape that occurs three or more times is
   treated as a deliberate repeated layout element (letterhead logos, form boxes) and is not flagged.

Known ambiguity (documented in docs/LIMITATIONS.md): a genuine document that prints the same emblem exactly twice
is indistinguishable from a pasted copy by pixels alone, so it yields a MEDIUM "review" signal, never HIGH.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

_MAX_SIDE = 1600
_DESC = 64


@dataclass
class Blob:
    x: int
    y: int
    w: int
    h: int
    desc: np.ndarray


def _ink_mask(gray: np.ndarray) -> np.ndarray:
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    bs = 31 if min(gray.shape) >= 200 else 15
    return cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, bs, 14)


def extract_blobs(image: Image.Image) -> tuple[list[Blob], float]:
    """Return compact graphic-element blobs in ORIGINAL image coordinates, plus the working scale."""
    gray = np.array(image.convert("L"))
    h0, w0 = gray.shape
    scale = min(1.0, _MAX_SIDE / max(h0, w0))
    if scale < 1.0:
        gray = cv2.resize(gray, (int(w0 * scale), int(h0 * scale)), interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    long_side = max(h, w)
    mask = _ink_mask(gray)

    k = max(7, int(round(0.012 * long_side)))
    merged = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(merged, connectivity=8)

    min_dim = max(40, int(0.04 * long_side))
    blobs: list[Blob] = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if min(bw, bh) < min_dim:
            continue
        if bw > 0.40 * w or bh > 0.40 * h:      # page-wide rules, tables, big text blocks
            continue
        aspect = bw / bh
        if aspect > 2.6 or aspect < 1 / 2.6:    # text lines / rules are elongated; seals & logos are compact
            continue
        crop = mask[y:y + bh, x:x + bw]
        ink_ratio = float(np.count_nonzero(crop)) / crop.size
        if ink_ratio < 0.04 or ink_ratio > 0.85:  # empty or solid blocks carry no shape information
            continue
        d = cv2.resize(crop, (_DESC, _DESC), interpolation=cv2.INTER_AREA).astype(np.float32)
        d -= d.mean()
        norm = float(np.linalg.norm(d))
        if norm < 1e-3:
            continue
        blobs.append(Blob(int(x / scale), int(y / scale), int(bw / scale), int(bh / scale), (d / norm).ravel()))
    return blobs, scale


def find_duplicate_graphics(image: Image.Image, min_corr: float = 0.93, max_blobs: int = 120) -> list[dict]:
    """Return pairs of graphic elements that are the same shape and occur exactly twice on the page."""
    blobs, _ = extract_blobs(image)
    if len(blobs) < 2 or len(blobs) > max_blobs:
        return []
    m = len(blobs)
    parent = list(range(m))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    pair_corr: dict[tuple[int, int], float] = {}
    for i in range(m):
        for j in range(i + 1, m):
            a, b = blobs[i], blobs[j]
            if abs(a.w - b.w) > 0.15 * max(a.w, b.w) or abs(a.h - b.h) > 0.15 * max(a.h, b.h):
                continue
            c = float(np.dot(a.desc, b.desc))
            if c >= min_corr:
                pair_corr[(i, j)] = c
                parent[find(i)] = find(j)

    groups: dict[int, list[int]] = {}
    for i in range(m):
        groups.setdefault(find(i), []).append(i)

    out = []
    for members in groups.values():
        if len(members) != 2:           # 1 = unique element, >=3 = repeated layout element (legitimate)
            continue
        i, j = members
        a, b = blobs[i], blobs[j]
        dx = abs((a.x + a.w / 2) - (b.x + b.w / 2))
        dy = abs((a.y + a.h / 2) - (b.y + b.h / 2))
        if max(dx, dy) < 1.1 * max(a.w, a.h):   # overlapping/adjacent: part of one drawing, not a pasted copy
            continue
        out.append({"a": [a.x, a.y, a.w, a.h], "b": [b.x, b.y, b.w, b.h], "correlation": round(pair_corr[(i, j)], 3)})
    return out

