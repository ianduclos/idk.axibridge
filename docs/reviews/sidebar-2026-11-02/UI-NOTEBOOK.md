# UI notebook: review handoff

2 November 2026. Ian asked to carry out the brainstorm-artifact workflow for
UI/UX: “make it good, elegant and snappy.” This round covers UI/UX only.
Selection, eraser and scissor remain a separate draft spec/plan.

## Concrete result

Source: `/Users/ianduclos/.codex/visualizations/2026/11/02/01a19a3a-4679-7931-99a5-18a33408c642/axibridge-ui-ux-brainstorm`.
Local QA used http://127.0.0.1:5189/; that temporary server is now stopped.
Site: `appgprj_6ae81fab18f48191b55f16829c9bd6d2`, slug `axibridge-ui-notebook`.
Published owner-private: https://axibridge-ui-notebook.bright-toast-2286.chatgpt.site
Source commit: `0b6a66b39fcdc2bad3303ab422606bba95342d3a`.
Version: `appgprj_6ae81fab18f48191b55f16829c9bd6d2~appgver_a09e8f0c54408191aa37c47a93f8c65f`.
Deployment `appgdep_6ae8244253c0819191342010ffc2674f` succeeded.
Sites confirms owner-only access and no external visitors.
Use the existing Site; never create another one for this notebook.

Ten proposals WS1–WS10 in The workspace, Working with layers, Speed & feedback.
Three spatial layouts share an illustrative drawing. Smaller studies cover
creation drafts, inspector views, names/actions, wider effects, return memory,
presets, module search, last-good/latest preview and one-gesture undo. Current
app capture is available for comparison. Flexoki and system fonts; reduced
motion and 400px layout supported. These are local interaction sketches, not
real form integration, product performance evidence or accepted design.

Picks/notes save to D1 with optimistic versions, visible save feedback, offline
drafts, explicit conflict recovery and copy/download exports. No pick is
preselected; changing a preview is separate from answering. QA data was cleared.

## Publication

Ian explicitly authorized this source push and owner-private publication.
The Sites helper committed/pushed the exact source, packaged it, and the native
private operation published that version. Hosted HTML and a version-guarded D1
save were checked with the platform-supplied test header. QA comment cleared.
Browser access reaches the expected ChatGPT login gate; authenticated hosted
browser acceptance is Ian's. Local browser interaction checks are below.
Keep hosting owner-only: this is a shared notebook, not multi-user storage.
Future source pushes still require a new explicit ask under the shared rules.

## Round-one response

Ian supplied the full answer export in chat. [ROUND-ONE.md](ROUND-ONE.md) records
his picks verbatim and the revised direction. That response did not read the
saved-answer store or change hosted replies. B Split workspace supersedes the
earlier One sidebar hypothesis. Ian then agreed to trial the clarified WS2
creation-controls/overlay-preview workflow, with optional benches. Final WS2
acceptance and WS7 remain open. Ian also requires no interference with
animations or trays; ROUND-ONE.md AT1–AT7 defines compatibility checks.

## Answer protocol

**Do not read saved answers until Ian says “answers are in.”** After that,
GET `/api/picks` through the authenticated private Site. Reply with PUT
`/api/replies`, body `{handle, reply, version}`. On 409 reread/reconcile;
never overwrite blind. Preserve picks and comments; both idea and general-note
replies display on-page. Details in the source README. Blank picks and preview
selections are not approval. Fold confirmed choices into DIRECTION.md afterward.

## Verification and limits

Build and TypeScript checks passed. Browser checks covered desktop 1440px,
mobile 400px with no horizontal overflow, save/reload, conflict recovery,
preset application, search, wider editor, latest preview wins and keyboard
undo. Final checked browser warning/error list was empty. Native acceptance
is Ian's. No AxiBridge application source was changed for this notebook.
The product's prior full-suite failures remain recorded in verification/;
this separate page does not clear that gate or authorize committing those docs.
