# text_fill: Python (left) vs Rust (right)

| # | params | identical | paths py/rs | vertices py/rs | ink mm py/rs | Hausdorff mm | xor area |
|---|---|---|---|---|---|---|---|
| 1 | `{"text": "Sphinx of black quartz,\njudge my vow."}` | no | 44/44 | 1254/1249 | 878.8/878.8 | 0.0039 | 0.020% |
| 2 | `{"text": "Bold & heavy 0123", "weight": 1000.0}` | no | 23/23 | 629/627 | 424.2/424.2 | 0.0000 | 0.000% |
| 3 | `{"text": "light italic slant", "weight": 300.0, "slant": -15.0}` | no | 23/23 | 729/724 | 412.5/412.5 | 0.0000 | 0.000% |
| 4 | `{"text": "casual mono {a@b}", "mono": 1.0, "casual": 1.0}` | no | 21/21 | 866/865 | 471.1/471.1 | 0.0002 | 0.012% |
| 5 | `{"text": "goggle oO8%", "size": 40.0, "weight": 800.0, "casual": 0.5}` | no | 27/27 | 993/993 | 1390.0/1390.0 | 0.0000 | 0.000% |
| 6 | `{"text": "coarse curves Sg", "size": 30.0, "flatten_tol": 1.0}` | no | 20/20 | 608/608 | 1164.6/1164.6 | 0.0005 | 0.010% |
| 7 | `{"text": "fine curves Sg", "size": 30.0, "flatten_tol": 0.02, "weight": 650.0}` | no | 17/17 | 1123/1122 | 993.4/993.4 | 0.0047 | 0.014% |
| 8 | `{"text": "naïve café — ✓ äöü ÆØ", "tracking_mm": 1.5, "line_spacing": 2.0, "slant": -7.0}` | no | 34/34 | 828/828 | 501.4/501.4 | 0.0094 | 0.690% |
