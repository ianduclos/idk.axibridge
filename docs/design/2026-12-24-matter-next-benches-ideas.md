# Which Matter hits become benches

Ian, 24 December 2026: "maybe show me some of the hits to decide what else we could turn into a bench".
Page: https://claude.ai/artifact/MsUV7d3BTKQMniAKJRrAfm (slug `a902e656-f84f-4c1a-8550-b06488e15bd4`, collection `picks`,
documents K1 to K8 and `general-K`). Three follow-up questions were answered in chat the same day. Page source: `.local/matter/hits/`.

## Structure
- **Two benches** (chat). Finishes: fills for Ian's own closed shapes. A second bench: generators that make the whole sheet.
  His note: "i would consider maybe grouping the fill ones, with the full generator ones".
- **One beam** (K5, yes) belongs to neither yet: "k5 idk, seems like a middle ground, maybe it could stand alone".
- Waxed areas could be sent to Finishes as shapes (the lead's idea, not his).

## Finishes bench
- **Mould** (K2, yes) and **Worn surface** (K4, yes: "these are amazing please yes"). These come **first** (chat): first as
  pictures on foreign shapes for him to judge, then built.
- Worn surface: the surface belongs to the sheet, the shapes cut it. No cracks (round 19). Under 7 hours a sheet.

## Whole-sheet bench
- **Waxed** (K3, yes): "shapewise, id make them closer to the first. like i llike the others compositionally but the first has
  better more bezier curves, which id like, and id go further". The first is `r21-skin` d05b, a lobe cut straight. So a picture
  round on new divisions comes before any building. Caution: sheets of only soft bulges were refused (rounds 17 and 20).
- **Slits** (K8, yes). In chat, later the same day: "slits could be part of the generator too". So they belong in the whole-sheet
  bench. The lead adds, as an idea to try in pictures: slits as one of the grounds Melting ground can use, not only a separate choice.
- **Melting ground** (K7, yes): "it can wait though, but this is great. maybe we develop it a bit further after."

## Later
- **Rubbed and thrown** (K6, maybe): "leave for later maybe".
- **Hidden drawing** (K1): left blank on the page; "maybe, later" in chat. The lead had it first; he didn't.

## Order
1. Mould and Worn surface on foreign shapes, pictures. 2. Build both in Finishes. 3. Waxed divisions, a picture round.
4. The whole-sheet bench with Waxed and Slits. 5. Melting ground, One beam. Steps 3 to 5 are the lead's order.

## Trial, 24 December: four surfaces on foreign outlines (`tools/matter/r23_lead_fills.py`)
Picture `.local/matter/out/r23-lead/fills.png`: A mould in dabs (r21 d04), B one drop (r18 a08), C scraped (r17 t03, no cracks),
D rose and olive (r18 a01, without the pull). Each on the three rough outlines of `r22_lead_own.py` and on one thin pair.
- No stroke leaves a shape by more than .6 mm in any of the eight. 3 to 9 s each to compute in Python, 30 to 110 m of line.
- C holds best on both sets (lead's read). B needs a drop placed inside the shapes, so the drop has to be a handle on the canvas.
- D: the first sheet's "dried" corner erased part of a shape; left out. A covers a small shape whole unless spread is held back.
- Not tried: very small shapes, overlapping shapes, frayed edges. Ian: "continue", taken as yes to all four.

## Built, 24 December
All four are in the Finishes bench (`native/app/RESULTS-finishes.md`, second half); step 2 of the order is done, Ian's hand test is open.
Next is step 3, the Waxed picture round.

## Step 3, the picture round (round 23, 24 December)
Twelve sheets, eight waxed on new curve divisions and four with slits as a melting ground; read in `tools/matter/results/round23-lead-read.md`. Ian, 25 December: "9-12 i dont like at all, rest are good enough".
- **Waxed** goes to the bench, on the round 23 divisions (`r23_curves_div.py`).
- **Slits as a ground for Melting ground** is dropped.
- The lead's call: the whole-sheet bench starts with Waxed alone. Slits, in the form of the hits page (K8), joins later as its own generator, after one sheet he likes.
