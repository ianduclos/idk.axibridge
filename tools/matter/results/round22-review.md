# Matter round 22: Ian's words (2026-12-23)
"really nice results. tbh the thin shapes are my favourites. id love to be able to apply these finishes on my own shapes. would that be possible?"
- Favourites: cover e11 slow bend, e12 slipped, e13 stops short. No single sheet refused. The lead had put waxed e06 first.

## Trial: the finish on foreign outlines (`tools/matter/r22_lead_own.py`)
`grown()` in `r22_cover_1.py` takes any polygons. On three rough outlines (a blob with a hole, a spiky star, a thin band), with the settings of e11, e12 and e13: 1.3 to 1.9 s to compute, 14,000 to 18,000 strokes, 2.4 to 2.9 h by the estimate, no stroke more than .6 mm outside a shape. Picture: `.local/matter/out/r22-lead/own-shapes.png`.
- Holes, sharp points and thin bands work. Same settings look different by shape: wide forms keep a bare or plain middle, narrow ones fill up.
- Not tried: mould and waxed on foreign shapes; very small shapes; open lines; outlines from a real drawing of his.
- For the app: a finish gives up to four pens, so it is not a normal effect on one layer; it would have to make one layer per pen that stay together. The stroke layer uses numba, which the app's venv doesn't have.
