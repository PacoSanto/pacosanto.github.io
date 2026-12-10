#!/usr/bin/env python3
"""
Hand-drawn style sketches over Roman's Orion Nebula image.

Reads the photograph, finds three real outlines in it (the blue cavity, the
reddish arms, the orange plume above the Trapezium), and draws two figures on
top of those outlines: a cave and a phoenix. Output is two transparent SVGs
whose viewBox matches the photograph, so they can be laid over it 1:1. The
photograph is never modified.

    python3 orion_sketch.py                       # uses ../roman-orion.jpg
    python3 orion_sketch.py --img PATH --out DIR --preview

Needs numpy, scipy, scikit-image, Pillow. --preview also needs inkscape.
Every number that shapes the drawing is in PARAMS below.
"""
import argparse, os, subprocess
import numpy as np
from PIL import Image
from scipy import interpolate, ndimage
from skimage import color, filters, measure, morphology

HERE = os.path.dirname(os.path.abspath(__file__))

PARAMS = dict(
    work_width=900,          # analysis resolution; all coordinates below are in this space
    seed=7,                  # same seed, same drawing
    # detection
    blue_pct=88, blue_sigma=10,        # blue excess: percentile threshold and smoothing
    red_pct=85, red_sigma=8, red_vmin=.12,
    plume_pct=96, plume_sigma=6,
    # cave
    cave_floor_y=690,        # the cavity outline is flattened below this line (None = keep the real dip)
    cave_inner=.035,         # second, inner wall line: shrink towards the centroid by this fraction
    stalactites=7, stalagmites=4,
    drip_len=(14, 42),       # min/max length of stalactites and stalagmites
    column_at=.68,           # where the column stands, fraction across the floor
    caver_at=.36,            # where the caver stands, fraction across the floor
    caver_h=34,              # caver height (a tiny figure against the cavity: it gives scale)
    # phoenix
    feathers=6, tail_rays=7, flames=4,
    wing_reach=1.0,          # outer wing tips are searched within this many cavity widths of the shoulder
    # line
    jitter=1.6,              # hand tremor, px in work space (about 1-2 px on screen)
    jitter_smooth=9,         # tremor correlation length, in samples
    width=(.45, 1.15),       # stroke half-width range: thin to thick along each line
    colour='#f6ead3', halo='rgba(10,10,14,.55)',
)


# ---------------------------------------------------------------- detection
def load(path, P):
    im = Image.open(path).convert('RGB')
    W, H = im.size
    k = P['work_width'] / W
    small = im.resize((P['work_width'], round(H * k)), Image.LANCZOS)
    return np.asarray(small).astype(float) / 255, (W, H), k


def components(mask, n, minsz=1500, close=6):
    mask = morphology.remove_small_objects(morphology.binary_closing(mask, morphology.disk(close)), minsz)
    lab = measure.label(mask)
    props = sorted(measure.regionprops(lab), key=lambda p: -p.area)[:n]
    out = []
    for p in props:
        cs = measure.find_contours((lab == p.label).astype(float), .5)
        c = max(cs, key=len)[:, ::-1]           # (x, y)
        out.append(dict(xy=c, mask=lab == p.label, centroid=np.array(p.centroid[::-1])))
    return out


def detect(a, P):
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    V = a.max(axis=2)
    blue = filters.gaussian(B - (R + G) / 2, P['blue_sigma'])
    red = filters.gaussian(R - B, P['red_sigma'])
    plume = filters.gaussian((R - B) * V, P['plume_sigma'])
    cav = components(blue > np.percentile(blue, P['blue_pct']), 2)
    cav = max(cav, key=lambda c: c['mask'].sum() * (c['centroid'][1] > a.shape[0] * .35))  # the big central one
    arms = components((red > np.percentile(red, P['red_pct'])) & (filters.gaussian(V, 8) > P['red_vmin']), 4)
    plm = components(plume > np.percentile(plume, P['plume_pct']), 3, minsz=600)
    plm = min(plm, key=lambda c: np.linalg.norm(c['centroid'] - cav['centroid']) - c['mask'].sum() / 50)
    return cav, arms, plm


# ---------------------------------------------------------------- geometry
def smooth_closed(xy, n=400, s=None):
    xy = measure.approximate_polygon(xy, 2.0)          # Douglas-Peucker
    if np.allclose(xy[0], xy[-1]):
        xy = xy[:-1]
    s = len(xy) * 4 if s is None else s
    tck, _ = interpolate.splprep([xy[:, 0], xy[:, 1]], s=s, per=True)
    u = np.linspace(0, 1, n, endpoint=False)
    return np.stack(interpolate.splev(u, tck), 1)


def smooth_open(pts, n=160):
    pts = np.asarray(pts, float)
    k = min(3, len(pts) - 1)
    tck, _ = interpolate.splprep([pts[:, 0], pts[:, 1]], s=len(pts) * 2, k=k)
    return np.stack(interpolate.splev(np.linspace(0, 1, n), tck), 1)


def resample(line, step=2.0, closed=False):
    if closed:
        line = np.vstack([line, line[:1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    n = max(4, int(d[-1] / step))
    t = np.linspace(0, d[-1], n)
    return np.stack([np.interp(t, d, line[:, 0]), np.interp(t, d, line[:, 1])], 1)


def normals(line):
    t = np.gradient(line, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-9
    return np.stack([-t[:, 1], t[:, 0]], 1)


class Pen:
    """Turns a centre line into a hand-drawn stroke: coherent tremor plus a width
    that swells and thins along the line, tapering at open ends."""
    def __init__(self, P):
        self.P, self.rng = P, np.random.default_rng(P['seed'])

    def noise(self, n, sigma, amp):
        z = ndimage.gaussian_filter1d(self.rng.normal(size=n + 60), sigma, mode='wrap')[30:30 + n]
        return z / (np.abs(z).max() + 1e-9) * amp

    def stroke(self, line, closed=False, scale=1.0, taper=True):
        P = self.P
        c = resample(np.asarray(line, float), 2.0, closed)
        n = len(c)
        nm = normals(c)
        c = c + nm * self.noise(n, P['jitter_smooth'], P['jitter'])[:, None]
        lo, hi = P['width']
        w = lo + (hi - lo) * (.5 + .5 * self.noise(n, n / 5 + 2, 1)) * scale
        if taper and not closed:
            e = np.minimum(np.arange(n), np.arange(n)[::-1]) / max(1, min(12, n / 4))
            w = w * np.clip(e, .25, 1)
        nm = normals(c)
        left, right = c + nm * w[:, None], c - nm * w[:, None]
        return np.vstack([left, right[::-1]])


# ---------------------------------------------------------------- figures
def cave(cav, P, pen, rng):
    ring = smooth_closed(cav['xy'])
    if P['cave_floor_y'] is not None:
        y0 = P['cave_floor_y']
        ring[:, 1] = np.where(ring[:, 1] > y0, y0 + (ring[:, 1] - y0) * .08, ring[:, 1])
    cen = ring.mean(0)
    inner = cen + (ring - cen) * (1 - P['cave_inner'])
    strokes = [pen.stroke(ring, closed=True, scale=1.15), pen.stroke(inner, closed=True, scale=.6)]
    top = inner[inner[:, 1] < cen[1] - (cen[1] - inner[:, 1].min()) * .45]
    bot = inner[inner[:, 1] > cen[1] + (inner[:, 1].max() - cen[1]) * .7]
    top = top[np.argsort(top[:, 0])]; bot = bot[np.argsort(bot[:, 0])]
    lo, hi = P['drip_len']

    def drips(edge, count, sign):
        xs = np.sort(rng.uniform(.08, .92, count))
        for f in xs:
            p = edge[int(f * (len(edge) - 1))]
            L, half = rng.uniform(lo, hi), rng.uniform(2.5, 5)
            tri = [(p[0] - half, p[1]), (p[0] + rng.uniform(-1.5, 1.5), p[1] + sign * L), (p[0] + half, p[1])]
            strokes.append(pen.stroke(np.array(tri), scale=.55))
            if sign > 0 and rng.random() < .6:                        # a drop under some stalactites
                strokes.append(pen.stroke(np.array([(p[0], p[1] + L + 5), (p[0] + .5, p[1] + L + 7)]), scale=.9))
    drips(top, P['stalactites'], +1)
    drips(bot, P['stalagmites'], -1)
    # a column: ceiling to floor, slightly waisted
    x = bot[int(P['column_at'] * (len(bot) - 1))][0]
    yt = top[np.argmin(np.abs(top[:, 0] - x))][1] if len(top) else cen[1] - 100
    yb = bot[np.argmin(np.abs(bot[:, 0] - x))][1]
    for dx in (-3, 3):
        col = [(x + dx * 3.4, yt), (x + dx * 1.4, yt + (yb - yt) * .2), (x + dx * .9, (yt + yb) / 2),
               (x + dx * 1.5, yt + (yb - yt) * .8), (x + dx * 3.8, yb)]
        strokes.append(pen.stroke(smooth_open(col, 40), scale=.7, taper=False))
    # the caver, with a headlamp
    fx, fy = bot[int(P['caver_at'] * (len(bot) - 1))]
    h = P['caver_h']; hy = fy - h
    body = [(fx, hy + h * .25), (fx, hy + h * .68)]
    legs = [(fx - h * .18, fy - 1), (fx, hy + h * .68), (fx + h * .18, fy - 1)]
    arms = [(fx - h * .2, hy + h * .5), (fx, hy + h * .35), (fx + h * .22, hy + h * .48)]
    for seg in (body, legs, arms):
        strokes.append(pen.stroke(np.array(seg), scale=.45, taper=False))
    t = np.linspace(0, 2 * np.pi, 24)
    head = np.stack([fx + h * .12 * np.cos(t), hy + h * .12 + h * .12 * np.sin(t)], 1)
    strokes.append(pen.stroke(head, closed=True, scale=.4))
    lamp = (fx + h * .1, hy + h * .08)
    ang, spread, L = np.deg2rad(-28), np.deg2rad(13), h * 4.2
    cone = [lamp, (lamp[0] + L * np.cos(ang - spread), lamp[1] + L * np.sin(ang - spread)),
            (lamp[0] + L * np.cos(ang + spread), lamp[1] + L * np.sin(ang + spread))]
    return strokes, dict(cone=cone, lamp=lamp)


def phoenix(cav, arms, plm, P, pen, rng, V):
    strokes = []
    ring = smooth_closed(cav['xy'])
    cen = ring.mean(0)
    width = ring[:, 0].ptp()
    # the body starts at the brightest point near the top of the cavity: the Trapezium
    x0, x1 = ring[:, 0].min(), ring[:, 0].max()
    y0 = ring[:, 1].min() - width * .25
    box = filters.gaussian(V, 6)[int(max(0, y0)):int(cen[1]), int(x0):int(x1)]
    iy, ix = np.unravel_index(np.argmax(box), box.shape)
    root = np.array([x0 + ix, max(0, y0) + iy])
    # spine: centres of horizontal slices of the real plume, from the root to its tip
    m = plm['mask']
    ys = np.where(m.any(1))[0]
    sl = [(np.where(m[y])[0].mean(), y) for y in ys[::18] if y < root[1] - 10]
    sl = sorted(sl, key=lambda p: -p[1])
    tck, _ = interpolate.splprep(np.array([tuple(root)] + sl).T, s=len(sl) * 400, k=min(2, len(sl)))
    spine = np.stack(interpolate.splev(np.linspace(0, 1, 120), tck), 1)
    strokes.append(pen.stroke(spine, scale=1.2))
    head = spine[-1]
    t = np.linspace(0, 2 * np.pi, 20)
    strokes.append(pen.stroke(np.stack([head[0] + 6 * np.cos(t), head[1] + 5 * np.sin(t)], 1), closed=True, scale=.6))
    strokes.append(pen.stroke(np.array([head + (-5, 1), head + (-17, 6), head + (-4, 5)]), scale=.5))
    for i in range(P['flames']):
        xs0 = head[0] + (i - (P['flames'] - 1) / 2) * 8
        yy = np.linspace(head[1] - 7, head[1] - rng.uniform(45, 75), 30)
        xx = xs0 + 4 * np.sin(np.linspace(0, rng.uniform(2.5, 4), 30) + i) + np.linspace(0, rng.uniform(-4, 10), 30)
        strokes.append(pen.stroke(np.stack([xx, yy], 1), scale=.7))
    # wings: from the shoulder to the outer tips of the real red arms, arching upward
    pts = np.vstack([a['xy'] for a in arms])
    shoulder = spine[len(spine) // 5]
    near = pts[(np.linalg.norm(pts - shoulder, axis=1) < width * P['wing_reach']) & (pts[:, 1] < cen[1])]
    tips = [near[np.argmin(near[:, 0] - .35 * (shoulder[1] - near[:, 1]))],
            near[np.argmax(near[:, 0] + .35 * (shoulder[1] - near[:, 1]))]]
    for tip in tips:
        v = tip - shoulder
        ctrl = shoulder + v * .45 + np.array([0, -abs(v[0]) * .35 - 20])
        edge = smooth_open([tuple(shoulder), tuple(ctrl), tuple(tip)], 90)
        strokes.append(pen.stroke(edge, scale=1.0))
        for j in range(1, P['feathers'] + 1):
            p = edge[int(j / (P['feathers'] + 1) * (len(edge) - 1))]
            L = 70 * (1 - j / (P['feathers'] + 2)) + rng.uniform(4, 16)
            d = np.array([-np.sign(v[0]) * .35, 1.0]); d = d / np.linalg.norm(d) * L
            strokes.append(pen.stroke(np.array([p, p + d]), scale=.5))
    # tail: a fan from the root down to the real lower outline of the cavity
    low = ring[ring[:, 1] > cen[1]]
    low = low[np.argsort(low[:, 0])]
    low = low[int(len(low) * .2): int(len(low) * .8)]
    ends = np.array([low[int(f * (len(low) - 1))] for f in np.linspace(0, 1, P['tail_rays'])])
    for e in ends:
        strokes.append(pen.stroke(np.array([root + (0, 8), e]), scale=.55))
    strokes.append(pen.stroke(smooth_open(ends, 80), scale=.9))
    return strokes


# ---------------------------------------------------------------- svg
def svg(strokes, size, k, label, P, extra=''):
    W, H = size
    def d(poly):
        poly = poly / k
        return 'M' + ' L'.join(f'{x:.1f},{y:.1f}' for x, y in poly) + 'Z'
    paths = '\n    '.join(f'<path d="{d(s)}"/>' for s in strokes)
    fs = W * .03
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">
  <!-- Sketch drawn by orion_sketch.py over NASA's Roman image of the Orion Nebula. Interpretation, not data. -->
  <defs>
    <filter id="halo" x="-5%" y="-5%" width="110%" height="110%">
      <feMorphology in="SourceAlpha" operator="dilate" radius="{2.2 / k:.1f}" result="d"/>
      <feGaussianBlur in="d" stdDeviation="{2.5 / k:.1f}" result="b"/>
      <feFlood flood-color="#0a0a0e" flood-opacity=".55"/>
      <feComposite in2="b" operator="in" result="h"/>
      <feMerge><feMergeNode in="h"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <g filter="url(#halo)" fill="{P['colour']}" stroke="none">
    {extra}
    {paths}
  </g>
  <text x="{W * .025:.0f}" y="{W * .025 + fs:.0f}" font-family="'Cormorant Garamond', Georgia, 'Times New Roman', serif" font-style="italic" font-size="{fs:.0f}" fill="{P['colour']}" filter="url(#halo)">{label}</text>
</svg>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--img', default=os.path.join(HERE, '..', 'roman-orion.jpg'))
    ap.add_argument('--out', default=HERE)
    ap.add_argument('--preview', action='store_true', help='also write detection and composite PNGs (needs inkscape)')
    a = ap.parse_args()
    P = PARAMS
    arr, size, k = load(a.img, P)
    cav, arms, plm = detect(arr, P)

    rng = np.random.default_rng(P['seed'])
    cs, lamp = cave(cav, P, Pen(P), rng)
    cone = ' L'.join(f'{x / k:.1f},{y / k:.1f}' for x, y in lamp['cone'])
    extra = f'<path d="M{cone}Z" fill="{P["colour"]}" fill-opacity=".16"/>'
    open(os.path.join(a.out, 'orion-cave.svg'), 'w').write(svg(cs, size, k, 'A cave carved by starlight', P, extra))

    rng = np.random.default_rng(P['seed'] + 1)
    ps = phoenix(cav, arms, plm, P, Pen(dict(P, seed=P['seed'] + 1)), rng, arr.max(axis=2))
    open(os.path.join(a.out, 'orion-phoenix.svg'), 'w').write(svg(ps, size, k, 'Phoenix', P))

    if a.preview:
        from PIL import ImageDraw
        im = Image.fromarray((arr * 255).astype(np.uint8)); dr = ImageDraw.Draw(im)
        for c, col in [(cav['xy'], (120, 200, 255))] + [(x['xy'], (255, 110, 90)) for x in arms] + [(plm['xy'], (255, 200, 60))]:
            dr.line([tuple(p) for p in c], fill=col, width=3)
        im.save(os.path.join(a.out, 'preview-detected.jpg'), quality=85)
        for name in ('orion-cave', 'orion-phoenix'):
            png = os.path.join(a.out, f'{name}.png')
            subprocess.run(['inkscape', os.path.join(a.out, f'{name}.svg'), '--export-type=png',
                            f'--export-filename={png}', '--export-width=900'], check=True, capture_output=True)
            ov = Image.open(png).convert('RGBA')
            base = Image.fromarray((arr * 255).astype(np.uint8)).convert('RGBA').resize(ov.size)
            Image.alpha_composite(base, ov).convert('RGB').save(os.path.join(a.out, f'preview-{name}.jpg'), quality=85)
            os.remove(png)
    print('written to', a.out)


if __name__ == '__main__':
    main()
