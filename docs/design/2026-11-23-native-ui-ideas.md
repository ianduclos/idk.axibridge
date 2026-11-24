# Native app UI: decisions from the review page, round one

Date: 2026-11-23. Decided by Ian on the review page and in chat.

Trigger, Ian, 2026-11-22: "during the next wave i wonder if its a good idea to
run some of the ui design decisions". On the bench: "the ui looks a bit off
though (bench)".

- Page: https://claude.ai/artifact/M2ECgeNLi85L2MXVMtbPSz (private). Source in
  `docs/reviews/native-ui-2026-11-23/`; option texts are in `content.js`.
- Answers: the page's `picks` collection, one document per handle (`pick`,
  `note`, `reply`). Read with `ArtifactData list` on `picks`.
- Three follow-ups were settled in chat the same day (Layers placement, knife,
  Gallery); they are marked "chat" below.
- Handles in parentheses. "Mine" marks a call I made where Ian left no pick.

Nothing here is built yet, except the zoom field (W6).

## The look, everywhere

These are Ian's words and apply to every surface, not one block.

- Buttons: "hate those circle buttons btw. too rounded and empty" (J4); "not
  crazy bout the color and the round buttons" (W4). Pills go. Buttons become
  low-radius, and one main action per surface is drawn filled.
- The bench "looks cheaper than the other view. colors too exaggeratedly
  different." (J14). A bench uses the main window's colours and type; it is
  the same window with other contents, not a second theme.
- The Plot dialog "feels off" (Z6) and he is "not sure about the look of plot
  window" (W12).
- Labels with colons go (J6). One label style in a column.
- Number fields must not be clipped at the panel edge (W10).

## Window

- **Arrangement: split** (W1 B). Layers on the left beside the rail, hideable;
  the Inspector full height on the right. Chat: build it with a switch that
  moves Layers under the Inspector on the right, shorter, so Ian can judge
  both in the real app ("Try both"). His W9 note asked for the second form.
- **A takeover replaces the canvas and the Inspector** (W2 B). The layer list
  stays; the try is a row in it.
- **A switcher in the title bar** (W3 B): Compose, Bench, Sheets, Plot. The
  title bar says where you are (W8 true).
- **Timeline** (W4 B, "maybe between a and b"): a dock with a lane per
  animated parameter, but lighter than drawn, and redesigned: colour and
  round buttons are not liked. Only while animating, as already decided.
- **Tray stays inside Sheets** (W5 A).
- **Zoom** (W6, his call left to me): 100 % is the paper at real size, with a
  Fit button. Built in the toolsmore branch.
- **Layers footer** (W7 true): the Photoshop buttons that do nothing should
  go. Needs a change in the pinned Craft framework; open.
- **Effect stack on screen twice** (W9 partly): "actually this might work i
  feel. just make it so double clicking the effect opens the effect in the
  inspector". Both lists stay; double click on an effect row in Layers opens
  that step in the Inspector.
- **Paper portrait in the document, landscape in a bench** (W11): "I think
  this is how it was on the other so leave it for now".
- **Held for later** (W12): diamonds after each animatable parameter when
  animation is on, "like davinci resolve". Fits the lanes of W4. Keys store a
  whole layer today, so per-parameter diamonds need the key model extended.
  Comes with the timeline redesign.

## Inspector and bench

- **A step's parameters open in the list, the row unfolding in place.** The
  palette at the selection (J1 D) was built and tried; Ian, 2026-11-24: "tbh
  i prefer a collapsible dropdown than this thing, unless its a whole popup
  where i can see all parameters and drag around". The palette stays as a
  setting, off by default (View > Step Parameters in a Palette). A movable
  window with every parameter is the open alternative, not built.
- **Label beside the dial** (J2 B), in the Inspector and the benches.
- **Dials in groups** (J3 true, J7 B): the web bench's groups for Territory.
  For a row of buttons such as the fill style: its own line, or aligned with
  the faders (his note). Generic benches need group names added to the
  modules one by one.
- **Keep is the main action** at the top of a bench (J4 true, J8 B).
- **A lock on each dial** (J9 B); the Locks section goes.
- **Tries in a column beside the paper** (J10 B), collapsible (J5: "maybe
  collapsible?"). Already true since the hand fixes: a dial edit updates the
  current try, only a jump adds one.
- **A switch shows the document faintly under the try** (J11 B).
- **Reopening a kept layer** (J12): by double click on the layer, a button,
  and a right click menu item (his note). Then Update is the main button with
  Keep as new beside it (B, mine).
- **The other benches get the same fixes**, "with discretion" (J13).

## Tools and pen

- **Editing with a key held** (Q1): Cmd held to drag points, arms and
  segments, as Photoshop. Changes from his note: a click on a point does not
  remove it (select it, press Delete); a modifier drags a single arm alone
  (Option, as Photoshop; he suggested Control).
- **A straight segment only moves** (Q2 A, "i feel, not certain").
- **Shift snaps to 15°** (Q3). **Rubber band: yes** (Q4).
- **Points are not clamped to the bed while placing** (Q5 A).
- **Corner or smooth: double click and Option both** (Q6 C).
- **After a path: back to Select unless Repeat is on** (Q7 A).
- **An options bar** (Q8 true, Q9, Q11): "maybe a horizontal bar appears with
  the relevant options for the current tool, like in photoshop"; "perhaps we
  make it more solid". A solid bar that is always there, so the canvas never
  jumps and the paper is not covered. Repeat and Subtract move into it and
  leave the rail. The shape kinds sit in it too (Q10 B).
- **Knife** (Q12, chat): stays its own tool (K), and shows what it does: the
  points of the layer under it, a preview of the cut while dragging, the
  pieces highlighted before release. His words: "a bit confusing as it is.
  like not intuitive what it does".
- **Tool keys stay** (Q13).

## Dialogs and plotting

- **Pens: a dialog** (Z1), redrawn "more like a list, kinda
  spreadsheety/databasey", the parameters in the row. The file path and the
  lines about saving leave the top.
- **Versions: a panel tab** (Z2).
- **Module Library: one catalogue** (Z3). His note: a separate button for a
  new empty layer and one for a new generator. Mine: the + in the Layers
  footer makes an empty drawing layer; a second button opens the catalogue.
- **Gallery** (Z4, chat): the large panel that folds to a corner panel while
  previewing on the canvas, as the web app. Same visual clean-up as the rest.
- **Sheets: a panel tab** (Z5, "more panel tab for me i feel. open to
  comments"). The canvas shows the sheet while the tab is in front, so Plot
  still plots what is shown. Its controls get groups and one main action.
  This overrides the Sheets entry of the title bar switcher only in form:
  Sheets is still a place the switcher names.
- **While plotting: a Plot workspace** (Z7 B, name to pick): the drawing with
  the pen position, the time left, the next pen, Stop. Stop is set apart.
- **Pen swap** (Z8): "a dropdown with each pen, with an option for all pens".
  Choose which pass to plot, or all in order.
- **A one-pen drawing uses that pen's heights** (Z9 keep).
- **Connect from the plot surface** (Z10 B): Connect and the backend choice
  where you plot.
- **Opening Plot does not start an engine silently** (Z11 B): it says none is
  running and offers to start one; connecting is a second visible step.
- **Stop moves nothing; a Return home button appears after** (Z12 B).

## Dropped, with the reason

- Arrangements A and C (W1): B is his pick of 2026-11-02 again.
- Plain drags for the pen (Q1), my leaning: he chose the held key.
- Any segment bends (Q2 B) and clamping to the bed (Q5 B), my leanings: he
  chose today's behaviour.
- Knife as a Pen mode (Q12 B): he chose making the tool readable instead.
- Gallery as a tab (Z4): "a bit tight innit".
- Sheets as a workspace (Z5), my leaning: he reads it as a tab.

## Order of building (mine)

After the open branches of the second wave are merged, in one pass per area
so that helpers do not collide in `main.rs`:

1. The look: buttons, bench colours, labels, clipped fields; bench shell
   (groups, Keep, locks, tries column, document switch, Update).
2. Window: split with the Layers switch, title bar switcher, takeover that
   keeps the layer list, options bar.
3. Pen and knife behaviour.
4. Plot workspace with connect, engine start, stop and home, pass choice;
   Pens list, Versions tab, one catalogue, Sheets tab.
5. Timeline redesign with lanes and diamonds.
