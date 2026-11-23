# Gesture Studies, exact against fast (`AXENGINE_GFAST=1`)

Each sheet: 8 seeds (7000 + 101 i), one row each, the exact drawing left and the fast one right; a green corner means bit-identical, a red one not. Ordered by how much the fast drawing moved (the median over seeds of the 95th percentile of the point distance, then the stroke count change). Written by `parity/gspeed_sheets.py`; the numbers are explained in `../../RESULTS-gspeed.md`.

| # | study | identical | exact ms | fast ms | x | strokes exact -> fast | ink change | point distance median / p95 / max (mm) | sheet |
|---|---|---|---|---|---|---|---|---|---|
| 1 | danced_chain | 0 / 8 | 1248 | 418 | 3.0 | 220 -> 222 | +0.13 % | 0.036 / 0.114 / 0.671 | [danced_chain.png](danced_chain.png) |
| 2 | two_voices | 0 / 8 | 1701 | 485 | 3.5 | 236 -> 222 | -0.04 % | 0.029 / 0.113 / 0.358 | [two_voices.png](two_voices.png) |
| 3 | brood_gallery | 0 / 8 | 42 | 29 | 1.4 | 57 -> 57 | -0.00 % | 0.000 / 0.112 / 0.125 | [brood_gallery.png](brood_gallery.png) |
| 4 | limb_signs_levitation | 0 / 8 | 308 | 153 | 2.0 | 60 -> 60 | +0.05 % | 0.008 / 0.109 / 0.268 | [limb_signs_levitation.png](limb_signs_levitation.png) |
| 5 | conversation | 0 / 8 | 141 | 130 | 1.1 | 102 -> 108 | +0.26 % | 0.006 / 0.107 / 0.230 | [conversation.png](conversation.png) |
| 6 | limb_signs | 0 / 8 | 368 | 197 | 1.9 | 64 -> 63 | +0.01 % | 0.008 / 0.106 / 0.242 | [limb_signs.png](limb_signs.png) |
| 7 | swell_answer | 0 / 8 | 73 | 40 | 1.8 | 24 -> 24 | +0.00 % | 0.000 / 0.101 / 0.391 | [swell_answer.png](swell_answer.png) |
| 8 | bold_swell | 0 / 8 | 76 | 39 | 1.9 | 15 -> 15 | +0.02 % | 0.000 / 0.097 / 0.456 | [bold_swell.png](bold_swell.png) |
| 9 | arch | 0 / 8 | 468 | 349 | 1.3 | 128 -> 131 | -0.06 % | 0.000 / 0.097 / 0.427 | [arch.png](arch.png) |
| 10 | annotated_page | 0 / 8 | 295 | 270 | 1.1 | 320 -> 317 | -0.03 % | 0.000 / 0.093 / 0.228 | [annotated_page.png](annotated_page.png) |
| 11 | swell_sentence | 0 / 8 | 59 | 35 | 1.7 | 64 -> 64 | -0.09 % | 0.000 / 0.087 / 0.304 | [swell_sentence.png](swell_sentence.png) |
| 12 | chorus | 0 / 8 | 234 | 157 | 1.5 | 116 -> 116 | -0.01 % | 0.000 / 0.087 / 0.304 | [chorus.png](chorus.png) |
| 13 | three_voices | 0 / 8 | 68 | 49 | 1.4 | 74 -> 74 | +0.05 % | 0.000 / 0.082 / 0.203 | [three_voices.png](three_voices.png) |
| 14 | merged_shadow | 0 / 8 | 612 | 268 | 2.3 | 32 -> 32 | -0.00 % | 0.005 / 0.078 / 0.126 | [merged_shadow.png](merged_shadow.png) |
| 15 | leaf_miner | 0 / 8 | 154 | 85 | 1.8 | 4 -> 4 | +0.00 % | 0.000 / 0.045 / 0.125 | [leaf_miner.png](leaf_miner.png) |
| 16 | hand_drift | 8 / 8 | 18 | 20 | 0.9 | 1 -> 1 | +0.00 % | 0.000 / 0.000 / 0.000 | [hand_drift.png](hand_drift.png) |
| 17 | drawing_and_measure | 8 / 8 | 22 | 20 | 1.1 | 374 -> 374 | +0.00 % | 0.000 / 0.000 / 0.000 | [drawing_and_measure.png](drawing_and_measure.png) |
| 18 | shape_atlas | 8 / 8 | 18046 | 1875 | 9.6 | 483 -> 483 | +0.00 % | 0.000 / 0.000 / 0.000 | [shape_atlas.png](shape_atlas.png) |
| 19 | numbered_atlas | 8 / 8 | 22 | 22 | 1.0 | 321 -> 321 | +0.00 % | 0.000 / 0.000 / 0.000 | [numbered_atlas.png](numbered_atlas.png) |
| 20 | dance_atlas | 8 / 8 | 2 | 2 | 1.1 | 296 -> 296 | +0.00 % | 0.000 / 0.000 / 0.000 | [dance_atlas.png](dance_atlas.png) |
| 21 | margin_chart | 8 / 8 | 12 | 12 | 1.0 | 200 -> 200 | +0.00 % | 0.000 / 0.000 / 0.000 | [margin_chart.png](margin_chart.png) |
| 22 | ledger_straight | 7 / 8 | 2125 | 293 | 7.3 | 276 -> 276 | +0.00 % | 0.000 / 0.000 / 1.795 | [ledger_straight.png](ledger_straight.png) |
| 23 | specimen_plate | 8 / 8 | 23 | 23 | 1.0 | 509 -> 509 | +0.00 % | 0.000 / 0.000 / 0.000 | [specimen_plate.png](specimen_plate.png) |
| 24 | river_taxonomy | 8 / 8 | 10 | 11 | 1.0 | 390 -> 390 | +0.00 % | 0.000 / 0.000 / 0.000 | [river_taxonomy.png](river_taxonomy.png) |
| 25 | rechain | 8 / 8 | 21 | 21 | 1.0 | 1 -> 1 | +0.00 % | 0.000 / 0.000 / 0.000 | [rechain.png](rechain.png) |
| 26 | dance_triptych | 8 / 8 | 5 | 5 | 1.0 | 522 -> 522 | +0.00 % | 0.000 / 0.000 / 0.000 | [dance_triptych.png](dance_triptych.png) |
| 27 | found_ground | 8 / 8 | 52 | 53 | 1.0 | 224 -> 224 | +0.00 % | 0.000 / 0.000 / 0.000 | [found_ground.png](found_ground.png) |
| 28 | morphing_belt | 8 / 8 | 13 | 14 | 1.0 | 1 -> 1 | +0.00 % | 0.000 / 0.000 / 0.000 | [morphing_belt.png](morphing_belt.png) |
| 29 | listen | 8 / 8 | 75 | 73 | 1.0 | 96 -> 96 | +0.00 % | 0.000 / 0.000 / 0.000 | [listen.png](listen.png) |
| 30 | river_zoom | 8 / 8 | 26 | 24 | 1.1 | 1 -> 1 | +0.00 % | 0.000 / 0.000 / 0.000 | [river_zoom.png](river_zoom.png) |
