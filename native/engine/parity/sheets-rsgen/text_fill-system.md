# text_fill-system: Python (left) vs Rust (right)

| # | params | identical | paths py/rs | vertices py/rs | ink mm py/rs | Hausdorff mm | xor area |
|---|---|---|---|---|---|---|---|
| 1 | `{"text": "Arial: Sphinx of black quartz", "font": "sys:/System/Library/Fonts/Supplemental/Arial.ttf#0"}` | no | 36/36 | 593/593 | 646.6/646.6 | 0.0000 | 0.000% |
| 2 | `{"text": "Times New Roman & 0123", "font": "sys:/System/Library/Fonts/Supplemental/Times New Roman.ttf#0"}` | no | 27/27 | 739/739 | 583.8/583.8 | 0.0000 | 0.000% |
| 3 | `{"text": "Georgia Bold Italic ?!", "font": "sys:/System/Library/Fonts/Supplemental/Georgia Bold Italic.ttf#0"}` | no | 32/32 | 748/748 | 543.3/543.3 | 0.0000 | 0.000% |
| 4 | `{"text": "Courier New {x}", "font": "sys:/System/Library/Fonts/Supplemental/Courier New.ttf#0"}` | no | 17/17 | 472/472 | 360.4/360.4 | 0.0000 | 0.000% |
| 5 | `{"text": "Helvetica face 0", "font": "sys:/System/Library/Fonts/Helvetica.ttc#0"}` | no | 21/21 | 401/401 | 382.3/382.3 | 0.0000 | 0.000% |
| 6 | `{"text": "Helvetica face 1", "font": "sys:/System/Library/Fonts/Helvetica.ttc#1"}` | no | 20/20 | 353/353 | 364.5/364.5 | 0.0000 | 0.000% |
| 7 | `{"text": "Avenir Next 2", "font": "sys:/System/Library/Fonts/Avenir Next.ttc#2"}` | no | 15/15 | 228/228 | 294.6/294.6 | 0.0000 | 0.000% |
| 8 | `{"text": "Menlo code();", "font": "sys:/System/Library/Fonts/Menlo.ttc#0"}` | no | 18/18 | 299/299 | 336.0/336.0 | 0.0000 | 0.000% |
