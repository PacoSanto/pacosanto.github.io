# Orion sketches

Hand-drawn style overlays for `posts/photography/photography-Roman.html` (section 03).

- `orion_sketch.py`: finds the real outlines in Roman's Orion image (blue cavity, reddish arms, orange plume),
  simplifies them (Douglas-Peucker + spline), adds a coherent 1-2 px tremor and a variable line width,
  and draws two figures on them.
- `orion-cave.svg`, `orion-phoenix.svg`: transparent, viewBox 0 0 1530 1600, laid 1:1 over `../roman-orion.jpg`.
  The photograph is never modified.

Regenerate (needs numpy, scipy, scikit-image, Pillow; `--preview` also needs inkscape):

```bash
cd img/post/photography/sketches
python3 orion_sketch.py                # writes the two SVGs here
python3 orion_sketch.py --preview      # also preview-detected.jpg and preview-orion-*.jpg (don't commit those)
python3 orion_sketch.py --img ../roman-orion.jpg --out /tmp/sketch-test
```

All tunable numbers are in `PARAMS` at the top of the script: detection thresholds, cave floor height,
number and length of stalactites, column and caver position, wing reach, tremor and line width, colour.
Coordinates are in a 900 px wide working space. Same `seed`, same drawing.
