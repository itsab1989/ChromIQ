# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Simulated camera photos of a chart with a KNOWN lens (for the lens
distortion tests and the bench in ~/Desktop/ChromIQ-work/2026-12-12_lens/).

The chart is a grid of patches in .cht units (mm, y down) with, like the
"Frame for camera photos" Beta, an outer ring of alternating white and black
frame patches and a centre cross of the same. It is put on paper, the paper
on a dark table, photographed through a homography (tilt, keystone, turn),
then through the lens (``RadialModel.forward`` maps straight -> photo, so each
photo pixel looks the paper up through ``inverse``), lit with a cos^4-like
fall-off, blurred a little, given noise and sRGB-encoded.

Every number the tests compare against comes out of :func:`make`: the
patches' true places in the photo and their true values there.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from workflow.cht_parser import ChtBox
from workflow.lens_distortion import RadialModel, apply_homography, homography


def _name(col: int, row: int) -> str:
    s = ""
    c = col
    while True:
        s = chr(ord("A") + c % 26) + s
        c = c // 26 - 1
        if c < 0:
            break
    return f"{s}{row + 1}"


def chart(cols=20, rows=14, size=8.0, seed=1, frame=True, cross=True, gap=0.0,
          row_gap=0.0):
    """``(boxes, linear colour per box (N, 3))``. *row_gap* is added between
    the rows only (ChromIQ's camera chart: touching columns, rows 1 mm
    apart)."""
    rng = np.random.default_rng(seed)
    boxes, cols_lin = [], []
    for r in range(rows):
        for c in range(cols):
            p, q = size + gap, size + gap + row_gap
            boxes.append(ChtBox(_name(c, r), c * p, r * q, c * p + size, r * q + size))
            edge = frame and (r in (0, rows - 1) or c in (0, cols - 1))
            mid = cross and (r == rows // 2 or c == cols // 2)
            if edge or mid:
                v = 0.86 if (r + c) % 2 == 0 else 0.03
                cols_lin.append([v, v, v])
            else:
                cols_lin.append(rng.uniform(0.02, 0.85, 3))
    return boxes, np.array(cols_lin, np.float32)


def enc_srgb(v):
    v = np.clip(v, 0, None)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


@dataclass
class Photo:
    image: np.ndarray            # (H, W, 3) float 0..1, sRGB-encoded, noisy
    model: RadialModel           # the true lens
    boxes: list
    colours: np.ndarray          # linear patch colours (N, 3)
    h_straight: np.ndarray       # .cht -> straight image homography
    corners_photo: list          # true patch-area corners in the photo
    centres_photo: np.ndarray    # true patch centres in the photo (N, 2)
    truth: np.ndarray            # true encoded value at each patch centre (N, 3)


def make(width=1200, height=900, *, pct_at_chart=-0.04, k2_share=0.0,
         fill=0.80, tilt=0.0, turn_deg=1.2, falloff=0.0, noise=1.5 / 255,
         seed=1, cols=20, rows=14, size=8.0, supersample=2, blur=True,
         quantise=True, frame=True, cross=True, gap=0.0,
         row_gap=0.0) -> Photo:
    """A photo. *pct_at_chart*: the lens stretch at the chart's farthest
    corner (-0.04 = 4 % barrel). *k2_share*: part of it carried by k2
    (a "moustache" when it has the other sign). *fill*: the chart's height
    as a fraction of the frame's. *tilt*: keystone (0.05 = the far edge 5 %
    narrower). *falloff*: light lost at the chart's corners."""
    boxes, lin = chart(cols, rows, size, seed, frame, cross, gap, row_gap)
    pitch = size + gap
    pitch_y = pitch + row_gap
    cw, ch = cols * pitch - gap, rows * pitch_y - gap - row_gap
    rng = np.random.default_rng(seed + 100)
    centre, unit = RadialModel.default_frame(width, height)
    # the chart in the straight picture
    hgt = fill * height
    wid = hgt * cw / ch
    if wid > 0.92 * width:
        wid = 0.92 * width; hgt = wid * ch / cw
    k = tilt * wid / 2
    q = np.array([[-wid / 2 + k, -hgt / 2], [wid / 2 - k, -hgt / 2],
                  [wid / 2, hgt / 2], [-wid / 2, hgt / 2]])
    a = np.deg2rad(turn_deg)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    q = q @ R.T + [centre[0] + 0.01 * width, centre[1] - 0.005 * height]
    src = [(0, 0), (cw, 0), (cw, ch), (0, ch)]
    hs = homography(src, q)
    # the lens: k1 (and k2) so that the chart's farthest corner stretches by pct
    rc = max(np.hypot(*(np.asarray(p) - centre)) for p in q) / unit
    k1 = pct_at_chart * (1 - k2_share) / rc ** 2
    k2 = pct_at_chart * k2_share / rc ** 4
    model = RadialModel.poly5(k1, k2, centre=centre, unit=unit, source="truth")
    # render
    hi = np.linalg.inv(hs)
    ss = supersample
    paper = np.array([0.88, 0.88, 0.86], np.float32)
    table = np.array([0.045, 0.040, 0.035], np.float32)
    out = np.zeros((height, width, 3), np.float32)
    offs = [(i + 0.5) / ss - 0.5 for i in range(ss)]
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    for oy in offs:
        for ox in offs:
            ux, uy = model.inverse(xx + ox, yy + oy)
            cx, cy = apply_homography(hi, ux, uy)
            cx = np.nan_to_num(cx, nan=-1e9); cy = np.nan_to_num(cy, nan=-1e9)
            ci = np.floor(cx / pitch).astype(np.int64)
            ri = np.floor(cy / pitch_y).astype(np.int64)
            inside = ((ci >= 0) & (ci < cols) & (ri >= 0) & (ri < rows)
                      & (cx - ci * pitch < size) & (cy - ri * pitch_y < size))
            onpaper = ((cx > -0.08 * cw) & (cx < 1.08 * cw)
                       & (cy > -0.08 * ch) & (cy < 1.08 * ch))
            idx = np.clip(ri, 0, rows - 1) * cols + np.clip(ci, 0, cols - 1)
            col = np.where(inside[..., None], lin[idx],
                           np.where(onpaper[..., None], paper, table))
            out += col
    out /= ss * ss
    if blur:
        s = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    s += np.roll(np.roll(out, dy, 0), dx, 1)
        out = s / 9.0
    # light
    cxs = np.array([(b.x1 + b.x2) / 2 for b in boxes])
    cys = np.array([(b.y1 + b.y2) / 2 for b in boxes])
    sx, sy = apply_homography(hs, cxs, cys)
    px, py = model.forward(sx, sy)
    corners_photo = [tuple(map(float, model.forward(*p))) for p in q]

    def light(x, y):
        if falloff <= 0:
            return np.ones_like(np.asarray(x, float))
        r = np.hypot(np.asarray(x) - centre[0], np.asarray(y) - centre[1])
        rcp = max(np.hypot(*(np.asarray(p) - centre)) for p in corners_photo)
        # cos^4-like: 1 / (1 + (r/f)^2)^2 with f so the corners lose *falloff*
        f = rcp / np.sqrt((1 - falloff) ** -0.5 - 1)
        return 1.0 / (1.0 + (r / f) ** 2) ** 2
    L = light(xx, yy).astype(np.float32)
    lin_img = out * L[..., None]
    img = enc_srgb(lin_img) + rng.normal(0, noise, lin_img.shape)
    img = np.clip(img, 0, 1).astype(np.float32)
    if quantise:
        img = np.round(img * 255) / 255
    truth = enc_srgb(lin[:] * light(px, py)[:, None]).astype(np.float32)
    return Photo(img.astype(np.float32), model, boxes, lin, hs, corners_photo,
                 np.stack([px, py], 1), truth)


def sample_quads(img, quads, model=None):
    """Mean of the pixels whose centres lie inside each quad (4 x 2 corners,
    image coordinates). With *model* (a RadialModel) the quads are in
    STRAIGHT coordinates and the pixels of the PHOTO *img* are tested
    through its inverse (the exact "boxes carried back into the photo" read;
    the window is the quad carried forward through the lens, which at 8 %
    distortion is 150 px from the straight one)."""
    h, w = img.shape[:2]
    out = []
    for qd in quads:
        qd = np.asarray(qd, float)
        win = qd if model is None else np.stack(model.forward(qd[:, 0], qd[:, 1]), 1)
        pad = 0 if model is None else 4
        lo = np.floor(win.min(0)).astype(int) - pad
        hi = np.ceil(win.max(0)).astype(int) + pad
        lo = np.maximum(lo, 0); hi = np.minimum(hi, [w - 1, h - 1])
        ys, xs = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1].astype(float)
        tx, ty = (xs, ys) if model is None else model.inverse(xs, ys)
        inside = np.ones_like(tx, bool)
        for i in range(4):
            x0, y0 = qd[i]; x1, y1 = qd[(i + 1) % 4]
            inside &= ((x1 - x0) * (ty - y0) - (y1 - y0) * (tx - x0)) >= 0
        if inside.sum() == 0:       # the other winding
            inside = np.ones_like(tx, bool)
            for i in range(4):
                x0, y0 = qd[i]; x1, y1 = qd[(i + 1) % 4]
                inside &= ((x1 - x0) * (ty - y0) - (y1 - y0) * (tx - x0)) <= 0
        out.append(img[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1][inside].mean(0))
    return np.array(out)
