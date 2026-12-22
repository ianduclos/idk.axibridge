"""Ian's round 1 notes laid onto the source images, graded by hand from his words.

3 keep or plainly loved · 2 warm ("quite nice", "strong potential") · 1 cool or
negative words · 0 drop. Finals are byte copies of an image in all/ (checked),
so a note on tool-4 is a note on s3-inherit_b. Rope finals exist twice (re-rendered);
the final-* one carries the note and the twin is listed in TWINS so it can be left out.
Whole-thread notes (tool "most promising", fold "cliche", wild "kitchy") are not spread
onto images.
"""
FINALS = {
 "almost": ["h84-field","run-209","i93-sheet","i96-sheet","run-202","h83-spikes"],
 "edge": ["h-country-15","h-scales-13","h-absent-13","f-relay-1","e-crowd-3","h-scales-12"],
 "errand": ["p17-hub-2","p15-three-1","p17-cross-4","p11-many-1","p17-tofro-2","p06-roped-1"],
 "fold": ["55-rows-from-memory-2","52-restrained","70-trunk-tall-again","41-two-lineages","60-page-dense","54-three-inks"],
 "rope": ["final-run-past-25","final-f-past-7","final-g-two-1","final-g-heavy-1","final-g-wound-1","final-e-mill"],
 "tool": ["p4-page","r1-seed05","s3-page_fan2","s3-inherit_b","p2-aim_arm","r1-seed04"],
 "wild": ["h74-form","h73-tall-sheet","g64-large-sheet","i84-low-loop","e47-doors","d03-one-hidden-twin"]}
TWINS = {"rope/" + n[6:] for n in FINALS["rope"]} | {"fold/36-trunk-tall"}
GRADES = {
 "almost": {3: "h84-field run-209 h83-spikes g71-blind run-204", 2: "i93-sheet f66-states"},
 "edge": {3: "a-solids-2 a-solids-2b a-solids-3 a-solids-3b a-solids-6b h-scales-13", 2: "d-limb-5", 1: "h-country-15"},
 "errand": {3: "p15-three-1 p02-push-b2 p06-tidy-2 p14-seam-on"},
 "fold": {3: "34-copy-of-frame", 2: "48-restrained"},
 "rope": {3: "final-run-past-25 final-f-past-7 final-g-heavy-1 final-g-wound-1 c-page h-scale-1 run-past-27",
          2: "final-g-two-1 f-past-2 f-past-4 f-past-8", 1: "final-e-mill b-vessel run-past-23"},
 "tool": {3: "p4-page s3-page_fan2 s3-inherit_b p2-aim_arm p1-wheel_boxes p2-aim_generations p2-heavy_document p2-ridge_strong",
          2: "r1-seed05 p1-heavy_rows p2-aim_sprung p2-ridge_errand p4-leftovers p4-rings_off r1-seed10 s2-wide_three",
          1: "p1-slack_learn r1-seed12", 0: "r1-seed04"},
 "wild": {3: "a05-reads-itself", 2: "g64-large-sheet b05-by-hand i84-low-loop",
          0: "h74-form h73-tall-sheet e47-doors d03-one-hidden-twin b03-over-the-edge r109-run r112-run"}}
MARK = {f"{t}/{n}": g for t, d in GRADES.items() for g, s in d.items() for n in s.split()}
