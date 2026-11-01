"""The bench status bar, as the user sees it: while a slow bench step runs the
bar names it with a live timer (and, when the server reports progress, a
percentage and the stage); afterwards it says how long the step took.
Server half: tests/test_bench_status.py."""
import re

from test_acceptance_ui import frontend_mode, server, ui  # noqa: F401

RECORDER = """() => {
  const bar = document.querySelector('#bench-status');
  const seen = window.__benchStatus = [];
  const snap = () => seen.push({
    label: bar.querySelector('#bench-status-label').textContent,
    elapsed: bar.querySelector('#bench-status-elapsed').textContent,
    msg: bar.querySelector('#bench-status-msg').textContent,
    visible: bar.getClientRects().length > 0,
  });
  new MutationObserver(snap).observe(bar, { subtree: true, childList: true, characterData: true, attributes: true });
  snap();
}"""


def ready(page):
    page.wait_for_function("() => document.querySelector('#gesture-studies-keep')?.disabled === false",
                           timeout=90_000)


def test_a_slow_study_shows_its_step_while_drawing_and_its_time_after(ui):
    ui.wait_for_function("() => !!document.querySelector('#gen-select option[value=gesture_studies]')",
                         timeout=20_000)
    ui.select_option('#gen-select', 'gesture_studies')
    ui.click('#btn-bench')
    ready(ui)
    status = ui.locator('#bench-status')
    assert status.is_visible()
    # the first drawing has finished: the bar says what it was and how long it took
    assert re.fullmatch(r'Study drawn in \d+(\.\d)? s', ui.locator('#bench-status-label').text_content())

    ui.evaluate(RECORDER)
    ui.select_option('#gs-study', 'danced_chain')          # several seconds, reported step by step
    ui.wait_for_function("() => /^Study drawn in /.test(document.querySelector('#bench-status-label').textContent)"
                         " && window.__benchStatus.some(s => s.label.startsWith('Drawing the study'))",
                         timeout=90_000)
    ready(ui)
    seen = ui.evaluate('() => window.__benchStatus')
    busy = [s for s in seen if s['label'].startswith('Drawing the study')]
    assert busy and all(s['visible'] for s in busy)
    # a live timer while it runs ...
    assert any(re.search(r'\d+(\.\d)? s$', s['elapsed']) for s in busy), busy
    # ... and, from the server's own progress, a percentage with the stage it is on
    assert any(re.match(r'\d+% · ', s['elapsed']) and s['msg'] for s in busy), busy
    final = ui.locator('#bench-status-label').text_content()
    assert re.fullmatch(r'Study drawn in \d+(\.\d)? s', final), final
    assert not ui.locator('#bench-status-elapsed').text_content()
    assert not ui.errors


def test_expanded_bench_head_clears_the_native_traffic_lights(ui):
    # In AxiBridge.app the title bar is transparent; an expanded bench fills the
    # window, so its head must leave the close/minimise/zoom corner empty.
    ui.evaluate("document.documentElement.dataset.shell = 'native'")
    ui.wait_for_function("() => !!document.querySelector('#gen-select option[value=gesture_studies]')",
                         timeout=20_000)
    ui.select_option('#gen-select', 'gesture_studies')
    ui.click('#btn-bench')
    ready(ui)
    if not ui.evaluate("document.querySelector('#process-popup').classList.contains('expanded')"):
        ui.click('#process-expand')
    title = ui.locator('#process-title').bounding_box()
    assert title['x'] >= 80, title
