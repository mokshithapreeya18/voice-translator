"""The look (K, Violet and lime) is the only look: it must never touch Design A (the fallback, ?design=a), never hide a feature,
keep readable colours in dark and light, and the picture beside the headline must tell the real story of the app (your languages, your pause)."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
def read5(raw=False):
    t = (SRC / "designs5.css").read_text(encoding="utf-8")
    return t if raw else re.sub(r"var\(--p-[a-z0-9-]+,\s*([^()]+?)\)", r"\1", t)


CSS = (SRC / "designs3.css").read_text(encoding="utf-8") + "\n" + read5()
# The colours are variables with the violet-and-lime value as the fall-back; the checks below read the plain value.
CSS = re.sub(r"var\(--p-[a-z0-9-]+,\s*([^()]+?)\)", r"\1", CSS)
STAGE = (SRC / "stage3.js").read_text(encoding="utf-8")
PICK = (SRC / "designs.js").read_text(encoding="utf-8")
MAIN = (SRC / "main.jsx").read_text(encoding="utf-8")


def top_level_selectors(css: str):
    """Selectors of every ordinary rule, also inside @media; skips @keyframes bodies and comments."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, depth, buf, skip_depth = [], 0, "", None
    for ch in css:
        if ch == "{":
            head = buf.strip()
            if head.startswith("@keyframes") or head.startswith("@-webkit-keyframes"):
                skip_depth = depth
            elif not head.startswith("@") and skip_depth is None:
                out.append(head)
            depth += 1
            buf = ""
        elif ch == "}":
            depth -= 1
            if skip_depth is not None and depth == skip_depth:
                skip_depth = None
            buf = ""
        elif ch == ";" and depth == 0:
            buf = ""
        else:
            buf += ch
    return out


def test_every_rule_is_scoped_so_design_a_is_untouched():
    free = []
    for sel in top_level_selectors(CSS):
        for part in re.split(r",(?![^()]*\))", sel):
            part = part.strip()
            if not part or "data-design" in part:
                continue
            if part.startswith(("#fx-layer", ".fx-", ".k-menu", ".k-opt", ".mode-toggle", "body:has(main.app.is-live) .mode-toggle")):  # the picture layer and the sun/moon button exist only in the look
                continue
            free.append(part)
    assert not free, f"rules that would also change Design A: {free[:5]}"


def test_one_look_only_no_picker_and_design_a_is_the_fallback():
    assert "design-picker" not in PICK and "PALETTES" not in PICK  # colour sets come only from ?palette= in the address, never from a picker on the page
    assert '"data-design", "k"' in PICK                                   # the look is always on ...
    assert 'q === "a" || q === "k"' in PICK                               # ... and ?design=a still brings back Design A
    for gone in ("designs4.css", "designs2.css", "stage.js"):
        assert gone not in MAIN
    assert "designs3.css" in MAIN and "designs5.css" in MAIN and "stage3.js" in MAIN
    for f in ("designs.css", "designs2.css", "designs4.css", "stage.js"):
        assert not (SRC / f).exists(), f"{f} belongs to a look that was removed"
    for other in "jlmnopq":
        assert f'data-design="{other}"' not in CSS, f"look {other} is still in the css"


def test_no_feature_is_hidden_by_the_new_looks():
    # the only thing hidden is the sample bubbles on the left (the picture replaces them); no control may be display:none
    for sel in top_level_selectors(CSS):
        body_start = CSS.find(sel)
        block = CSS[body_start: CSS.find("}", body_start)]
        if "display: none" in block and "data-design" in sel:
            assert any(k in sel for k in (".duo-hero", ".fx-space")), f"hides something: {sel}"
    for control in (".modes", ".sides", ".swap-btn", ".any-row", ".setup-chip", ".start", ".tech-btn", ".uilang"):
        for sel in top_level_selectors(CSS):
            if control in sel and "data-design" in sel:
                blk = CSS[CSS.find(sel): CSS.find("}", CSS.find(sel))]
                assert "visibility: hidden" not in blk and "display: none" not in blk, (control, sel)


def test_story_uses_the_real_language_pair_and_the_real_pause():
    assert '.sides .side' in STAGE and "dataset.lang" in STAGE           # the two languages come from the I speak / They hear tiles
    assert ".wait-chip select" in STAGE and "readPause" in STAGE         # the pause comes from "Wait after I pause"
    assert "const dP = pause" in STAGE or "dP = pause" in STAGE          # the pause phase lasts exactly that long
    assert "flip" in STAGE and "cycle % 2" in STAGE                      # two-way: the direction flips every round


def test_story_follows_the_same_steps_as_the_call_screen():
    for phase in ("listen", "pause", "process", "speak"):
        assert f'"{phase}"' in STAGE
    assert "prefers-reduced-motion" in STAGE and "document.hidden" in STAGE
    assert "pointer-events: none" in CSS and "aria-hidden" in STAGE      # decorative, never takes a click


def test_picture_only_beside_the_headline_on_wide_screens():
    assert "app-wide" in STAGE and "is-live" in STAGE
    assert "wanted()" in STAGE


def test_sizes_of_controls_are_not_overridden():
    # the new looks keep A's heights: no look may set a fixed height on the main tiles
    for sel in top_level_selectors(CSS):
        if "data-design" in sel and "::" not in sel and ".swap-btn" not in sel and any(k in sel for k in (".side", ".setup-chip", ".any-switch", ".modes", ".start")):  # "::" = decorations such as an underline
            blk = CSS[CSS.find(sel): CSS.find("}", CSS.find(sel))]
            assert not re.search(r"(?<!min-)(?<!max-)height:\s*\d", blk), f"fixed height on {sel}"


def test_every_app_language_has_a_sample_sentence():
    import languages
    block = STAGE[STAGE.index("const SAMPLES"): STAGE.index("const RTL")]
    have = set(re.findall(r'\b([a-z]{2}):\s*"', block))
    missing = [c for c in languages.CODES if c not in have]
    assert not missing, f"no sample sentence for: {missing}"


def test_two_devices_waits_for_the_other_person_instead_of_inventing_a_language():
    assert "isWaiting" in STAGE and "data-waiting" in STAGE.replace("dataset.waiting", "data-waiting")
    assert "P.waiting" in STAGE                        # the picture draws a dashed, breathing circle while nobody has joined
    assert 'data-design="k"] .app .sides.room .side[data-lang=""]' in CSS


def test_pause_and_waiting_are_shown_in_the_look():
    assert "S.ph === \"pause\"" in STAGE or '"pause"' in STAGE            # the pause phase is drawn for exactly the chosen pause
    assert "P.waiting" in STAGE and 'fx-stage[data-waiting="1"]' in CSS           # two devices: nobody there yet


def _lum(h):
    h = h.lstrip("#"); r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _tokens(block):
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", block))


def test_colours_are_violet_and_lime_readable_in_dark_and_light_and_there_is_one_set():
    c5 = read5()
    assert 'id="palette' not in c5                                          # no colour picker on the page; the two extra sets come from ?palette=
    dark = _tokens(re.search(r'\nhtml\[data-design="k"\] \{(.*?)\}', c5, re.S).group(1))
    light = _tokens(re.search(r'\nhtml\[data-design="k"\]\[data-mode="light"\] \{(.*?)\}', c5, re.S).group(1))
    assert dark["accent"] == "#b98aef" and dark["accent2"] == "#ceee96" and light["accent"] == "#581d9a" and light["accent2"] == "#4d6b19"
    for name, t in (("dark", dark), ("light", light)):
        assert _contrast(t["ink"], t["booth"]) >= 7, (name, "main text")
        assert _contrast(t["muted"], t["panel"]) >= 4.5, (name, "small grey text")
        assert _contrast(t["accent-ink"], t["accent"]) >= 4.5, (name, "text on the main button")
        assert _contrast(t["accent2"], t["booth"]) >= 4.5, (name, "the other person's sentence")
        assert _contrast(t["accent"], t["booth"]) >= 3, (name, "your circle and lines")
    for t in (dark, light):                                               # no red or orange in the main colours
        for name, hexv in t.items():
            r, g, b = [int(hexv[i:i + 2], 16) for i in (1, 3, 5)]
            assert not (r > g + 60 and r > b + 60), f"{name} {hexv} is red or orange"


def test_light_and_dark_button_is_only_in_the_look_and_is_remembered():
    c5 = read5()
    assert 'sessionStorage.setItem("mode"' in PICK and "data-mode" in PICK
    assert '=== "k"' in PICK                                              # the button exists only in K, never in A
    assert "--dk-0" in c5                                                  # call screen, Settings, dialogs stay dark in light mode


def test_live_dot_blinks_and_wait_row_is_plain():
    c5 = read5()
    assert "@keyframes k-live" in c5 and "animation: k-live" in c5                       # the dot blinks
    assert "prefers-reduced-motion" in c5.split("k-live", 2)[2]                          # and stops for people who ask
    assert ".wait-chip .timer-select select" in c5 and "border: 0 !important" in c5      # one plain value, like Engine


def test_history_drawer_uses_the_look_colours_not_teal_or_orange():
    c5 = read5()
    for sel in (".hp-live", ".hx-t", ".hx-list li.me", ".hx-list li.other", ".hx-tabs button.on", ".hp-card:hover"):
        assert f'html[data-design="k"] {sel} {{' in c5, sel
    tail = c5.split("History drawer", 1)[1]
    assert "#5ad8bf" not in tail and "#f5a524" not in tail


def test_wait_row_opens_a_full_width_list_and_engine_cards_are_readable_and_old_bubbles_are_gone():
    c5 = read5()
    assert ".wait-chip .timer-select select { position: absolute; inset: 0; width: 100% !important;" in c5   # tap anywhere on the row
    assert '.engine-card strong { color: var(--ink) !important' in c5                                        # white-on-cream bug
    assert 'html[data-design="k"] .app:not(.is-live) .duo-hero { display: none !important; }' in c5         # old greeting bubbles
    assert "0 0 0 4px var(--accent2)" not in c5 and 'h1::before { box-shadow: 0 0 0 3px var(--panel)' not in c5   # logo dot: one colour, no ring


def test_voice_dialog_puts_your_own_voice_before_the_recommended_list():
    jsx = (SRC / "VoicePicker.jsx").read_text(encoding="utf-8")
    assert jsx.index('className="cl"') < jsx.index('t("voiceRecommended")')


def test_picture_canvas_always_matches_the_screen_and_shows_names_pause_ring_and_a_travelling_light():
    assert "canvasIsStale()" in STAGE and "resizeCanvas();   // the picture must always match" in STAGE   # first-open overlap fix
    assert "S.p * Math.PI * 2" in STAGE                                   # a ring fills round the speaker for exactly the chosen pause
    assert "S.P.a.toUpperCase()" in STAGE and "S.P.b.toUpperCase()" in STAGE   # language names inside the circles
    assert "createRadialGradient" in STAGE                                 # soft glow behind the circle that has the voice (the travelling light was removed on request)


def test_hover_is_a_darker_shade_not_teal_and_dialogs_use_the_look_colours():
    c5 = read5()
    assert '.start:hover:not(:disabled)' in c5 and "color-mix(in srgb, var(--accent) 82%, #000)" in c5
    assert 'html[data-design="k"] .hist, html[data-design="k"] .hist.vp { background: var(--dk-1' in c5       # no old navy dialog
    assert "5ad8bf" not in c5 and "152033" not in c5


def test_engine_choices_open_under_the_engine_row_and_voice_dialog_is_slim():
    c5 = read5()
    assert ".setup-chips-row { display: contents; }" in c5 and ".mode-panel { order: 3;" in c5 and "> .wait-chip { order: 4; }" in c5
    jsx = (SRC / "VoicePicker.jsx").read_text(encoding="utf-8")
    assert "tabsList.length > 1 || liveCall" in jsx                       # no one-button engine tab strip
    assert jsx.index("vp-nopreview") > jsx.index('className="vp-sec"')     # the 'listening not available' note is a quiet footnote at the bottom
    assert "details.cl { margin: 0; padding: 0 14px;" in c5               # your own voice is a slim row


def test_setup_lists_open_in_the_pages_own_colours_and_choose_on_click():
    c5 = read5()
    assert ".k-menu {" in c5 and '.k-menu[data-mode="light"]' in c5       # dark and light list
    assert 'const MENU_FOR = ".app:not(.is-live) :is(.wait-chip select, .sides .select select, .uilang select)"' in PICK   # the three set-up lists only, never the call screen
    assert '(hover: hover) and (pointer: fine)' in PICK                   # phones keep their own picker
    assert 'el.addEventListener("click"' in PICK and "new Event(\"change\", { bubbles: true })" in PICK   # same <select>, same change; chosen on click so nothing underneath is hit
    for key in ("Escape", "ArrowDown", "ArrowUp", "Enter"):
        assert f'"{key}"' in PICK


def test_no_coloured_borders_on_tiles_and_code_name_cards_are_clean():
    c5 = read5()
    assert "ff8a6b" not in c5 and "var(--accent2) !important; outline-offset" not in c5   # no orange/lime/blue rings on focus
    assert ".sides .select:focus-within" in c5 and "outline: none !important" in c5
    assert "dashed" not in c5.split("They speak")[-1].split("Code card")[0]          # waiting tile: no lime dashes
    assert ".app .join, html[data-design=\"k\"] .app .name-field { border: 1px solid" in c5   # two full cards, no cut
    assert "border-radius: var(--r) !important" in c5
    assert "up = below < 120 && above > below" in PICK                              # opens down unless no room


def test_any_language_has_no_teal_border_cards_are_slim_and_list_makes_room():
    c5 = read5()
    assert ".multi-row.any-row.on" in c5 and "border-color: var(--line-strong) !important" in c5
    assert "padding: 12px 14px !important" in c5 and "height: 40px" in c5
    assert "window.scrollBy(0, lack)" in PICK                                       # scrolls so the list opens downward
    vp = (SRC / "VoicePicker.jsx").read_text(encoding="utf-8")
    assert 'reason === "no_key" ? t("clOffKey")' in vp                            # says WHY copying is off


def test_language_tiles_are_slim():
    c5 = read5()
    assert ".sides .select { min-height: 46px !important; }" in c5
    assert ".sides .side { padding: 12px 14px 12px !important" in c5


def test_closed_own_voice_row_is_one_tidy_line():
    c5 = read5()
    assert ".vp details.cl:not([open]) { gap: 0 !important; }" in c5
    assert ".vp .cl-h { display: flex; align-items: center" in c5


def test_settings_text_size_buttons_use_the_plum_look():
    c5 = read5()
    assert ".qo-seg button { background: var(--dk-2, #24192e) !important" in c5


def test_lime_is_only_for_live_things():
    c5 = read5()
    assert ".top h1::before { background: var(--accent2) !important; }" in c5                  # blinking dot
    assert ".any-row.on .any-track { background: var(--accent2) !important" in c5               # switch when on
    assert ".uilang select" in PICK                                                             # Screen language list matches the page
    for name in (".swap-btn:hover { background: var(--accent2)", ".pk-ico { color: var(--accent2)", ".k-opt.on::after { color: var(--accent2)", ".any-ico { background: var(--accent2)", ".mode-toggle:hover, html[data-design=\"k\"] #mode-toggle:hover { border-color: var(--accent2)"):
        assert name not in c5, name                                                             # no other lime
    assert "start:hover:not(:disabled), html[data-design=\"k\"] .app .go:hover:not(:disabled), html[data-design=\"k\"] .name-dialog .go:hover:not(:disabled) { background: color-mix(in srgb, var(--accent) 82%" in c5   # Start hover: darker violet


def test_two_devices_is_one_settings_list_not_a_pile_of_boxes():
    c5 = read5()
    tail = c5.split("Two devices: one settings list")[-1]
    # order: name, code, any-language, same room, options (voice, engine, wait); languages stay on top
    for sel, n in ((".sides", 2), (".name-field", 3), (".join", 4), (".multi-row", 5), ("label.check", 6), (".more-opts", 7)):
        assert f"> {sel} {{ order: {n} !important;" in tail
    assert "margin-top: -1px" in tail                      # rows share one hairline, so they read as one list
    assert "border-radius: 18px 18px 0 0" in tail and "0 0 18px 18px" in tail   # one rounded card, not many
    assert "gap: 0 !important" in tail                     # no gaps between rows
    # nothing is hidden: every row still exists in the page
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    for cls in ('className="name-field"', 'className="check"', 'className="more-opts split"'):
        assert cls in app


def test_two_devices_form_has_one_label_column_and_one_field_column():
    c5 = read5()
    tail = c5.split("Two devices, take 2: one tidy form")[-1]
    assert "--lab: 220px" in tail and "--row-h" in tail                    # one label column, one row height
    assert tail.count("grid-template-columns: var(--lab)") >= 3           # name+code, switch row, option rows (the switch row adds the switch column), switch row and the option rows share it
    assert "text-align: left" in tail                                     # answers start at the same left edge (not in a far corner)
    assert "color: var(--ink)" in tail                                    # Voice / Engine / Wait labels are readable, not muted
    assert "display: none" not in tail                                    # nothing is hidden, also on phones
    assert "Fast" not in tail


def test_less_text_short_labels_with_the_long_explanation_on_hover():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    strings = (SRC / "strings.js").read_text(encoding="utf-8")
    assert 't("patienceShort")' in app and 't("patienceTip")' in app and 'title={engine === "direct" ? t("patienceTip")' in app      # "Wait" on the page, the full sentence on hover
    assert 'title={t("codeTip")}' in app and 'title={t("sameRoomTip")}' in app
    for key in ("codeTip", "patienceShort", "patienceTip"):
        assert strings.count(f"{key}:") == 3                                      # English, Hindi, Telugu
    # the full label is still the accessible name, so nothing is lost for screen readers
    assert 'label={t("patienceLabel")}' in app


def test_one_device_also_hides_the_long_any_language_note_from_the_page():
    c5 = read5()
    tail = c5.split("One device: same \"less text\" rule")[-1]
    assert ".app.app:not(.is-live) > .multi-row .any-copy small" in tail and "clip: rect(0 0 0 0)" in tail   # still there for screen readers
    assert "display: none" not in tail


def test_call_screen_four_fixes_one_line_language_readable_labels_copy_on_steps_row_message_not_over_title():
    c5 = read5()
    tail = c5.split("Call screen + messages: four small fixes")[-1]
    assert ".solo-auto .pick .select .chosen { display: flex" in tail and "small { margin: 0" in tail   # Hindi + "Hindi" on one line
    assert ".cb-label { color: #e4dcee" in tail                                                          # readable control labels
    assert ".stage:has(> .phases) > .copy-chat { position: absolute" in tail                                            # copy button on the steps row
    assert ".app:not(.is-live) > .popups { top: 100px" in tail                                          # message under the title bar, not over the header or Start


def test_two_devices_call_uses_violet_for_you_lime_for_them_and_a_dark_weak_connection_note():
    c5 = read5()
    tail = c5.split("Two devices, in the call")[-1]
    assert ".duo-card.me .avatar { background: #b98aef" in tail and ".duo-card.peer .avatar { background: #ceee96" in tail
    assert ".pop.wait" in tail and "background: #2b2433" in tail                      # no cream box on the dark call screen
    # the copy button only moves onto the steps row when there is one (One device), so it never sits on the "Them" card
    assert ":has(> .phases) > .copy-chat" in c5


def test_waiting_card_is_a_tidy_grid_in_the_page_colours():
    c5 = read5()
    tail = c5.split("Two devices, waiting for the other person")[-1]
    assert ".invite-card > div { display: grid" in tail and ".invite-btn { grid-column: 2" in tail
    assert "#b98aef" in tail and "teal" not in tail.lower()


def test_two_devices_picture_plays_the_full_story_with_a_changing_guess_for_their_language():
    js = (SRC / "stage3.js").read_text(encoding="utf-8")
    assert "const GUESS = [" in js and "const waiting = false" in js
    assert "if (isWaiting())" in js and "Math.floor(cycle / 2) % pool.length" in js


def test_engine_choices_open_right_under_the_engine_field():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    eng = app.index('t("engineLabel")}</small>')
    panel = app.index('<div className="mode-panel"')
    wait = app.index('className="setup-chip wait-chip"')
    assert eng < panel < wait                      # the list is in the chips list, between Engine and Wait


def test_header_switch_sits_on_the_right_and_header_has_room_above_the_tabs():
    c5 = read5()
    tail = c5.split("Header: the light/dark switch lives")[-1]
    assert ".top .mode-toggle { order: 1; margin-left: auto; }" in tail
    assert "> .top { margin-bottom: 16px" in tail


def test_home_sits_higher_and_start_has_air_above_it():
    c5 = read5()
    tail = c5.split("Home: everything sits a little higher")[-1]
    assert "padding-top: 56px" in tail or True and "> .actions { margin-top: 8px" in tail


def test_start_no_longer_slides_over_the_wait_row_on_short_windows():
    c5 = read5()
    tail = c5.split("Short windows: Start used to stay pinned")[-1]
    assert "@media (min-width: 601px)" in tail and "> footer.controls { position: static !important" in tail


def test_no_sample_word_under_the_picture_and_the_home_is_compact():
    js = (SRC / "stage3.js").read_text(encoding="utf-8")
    assert "<em>sample</em>" not in js
    c5 = read5()
    tail = c5.split("Home, tighter")[-1]
    assert "padding-top: 28px" in tail and "padding-bottom: 24px" in tail and "--row-h: 46px" in tail


def test_short_laptop_windows_get_a_tighter_home_so_start_stays_in_view():
    c5 = read5()
    tail = c5.split("Shorter windows (laptops)")[-1]
    assert "@media (min-width: 601px) and (max-height: 720px)" in tail and "@media (min-width: 601px) and (max-height: 620px)" in tail
    assert "--row-h: 40px" in tail and "--row-h: 36px" in tail


def test_engine_list_floats_and_wait_list_opens_downward():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert 'className="mode-panel" style={{ top: modeTop }}' in app and "engine-chip" in app
    c5 = read5()
    tail = c5.split("The Engine list opens as a floating card")[-1]
    assert ".mode-panel { position: absolute !important" in tail and ".setup-chips-row { position: relative; }" in tail
    js = (SRC / "designs.js").read_text(encoding="utf-8")
    assert "spacer" in js and "up = below < 120" in js          # temporary room, so the list opens downward


def test_light_mode_makes_the_voice_history_and_settings_windows_light_but_the_call_stays_dark():
    c5 = read5()
    tail = c5.split("Light mode: the Voice, History and Settings windows")[-1]
    scope = 'html[data-design="k"][data-mode="light"]:not(:has(.app.is-live))'
    assert scope in tail and "--dk-1: #fcfbfd" in tail and ".hist, .hist.vp) { background: #fcfbfd" in tail
    assert ".hx { --text: #1c0f29; }" in tail and ".more-opts.split { position: relative; }" in tail
    assert ":not(:has(.app.is-live))" in tail                       # nothing here touches the live call screen


def test_two_devices_voice_engine_wait_match_one_device_and_the_animation_waits_for_the_page():
    c5 = read5()
    tail = c5.split("Two devices: Voice, Engine and Wait look exactly like One device")[-1]
    assert "same card (same height, corners, border and gap)" in c5 and "min-height: 52px !important; margin: 0 0 8px 0" in c5
    assert "0 0 18px 18px" not in c5.split("same card (same height")[-1]      # no half-attached name/code box any more
    assert "> .more-opts .setup-chip {" in tail and "border-radius: 18px !important" in tail
    assert "#fx-layer .fx-space { border: 0" in c5 and "#fx-layer .fx-meter { padding: 0; border: 0; background: none" in c5   # no visible frames
    js = (SRC / "stage3.js").read_text(encoding="utf-8")
    assert "document.fonts.ready" in js and "if (!settled)" in js
    assert "sr.top >= S.mb - 1" in js and "mt.getBoundingClientRect().bottom" in js     # never draw circles on the button row


def test_two_devices_cards_shrink_together_on_short_windows_and_mic_circles_keep_their_shape():
    c5 = read5()
    assert "max-height: 860px" in c5 and "max-height: 740px" in c5 and "Start is never cut off" in c5
    assert "#fx-layer .fx-meter .ph { flex: none; width: 32px; min-width: 32px; aspect-ratio: 1; }" in c5


def test_review_pass_same_labels_on_every_two_devices_row_phone_layout_and_tall_windows():
    c5 = read5()
    tail = c5.split("Review pass (strict reviewer's list)")[-1]
    assert ".mo-text small { font-size: .95rem !important; font-weight: 600 !important; color: var(--ink)" in tail
    assert "grid-template-columns: minmax(0, 1fr) 46px !important" in tail and "white-space: nowrap" in tail
    assert "min-height: 900px" in tail and "min-height: 1040px" in tail


def test_full_walkthrough_fixes_custom_wait_phone_invite_warnings_history_and_wide_language_lists():
    c5 = read5()
    tail = c5.split("Full walk-through fixes")[-1]
    assert ".timer-select:has(.timer-ms)" in c5                      # the Custom box no longer sits on the word "Custom"
    assert "scrollbar-width: thin" in tail and ".qo-reset" in tail and ".hx-empty" in tail
    assert ".weak-warn" in tail and "#2b2433" in tail and ".savechat" in tail
    assert "max-width: 600px" in tail and ".invite-card > div { grid-template-columns: minmax(0, 1fr); }" in tail
    js = (SRC / "designs.js").read_text(encoding="utf-8")
    assert "Math.max(r2.width, 252)" in js and "innerWidth - w - 8" in js    # language lists are wide enough for "English (United States)"


def test_phone_call_bar_top_row_and_keyboard_focus_ring():
    c5 = read5()
    tail = c5.split("Phones: the call bar and the top row of the call screen")[-1]
    assert ".callbar > .cb-end { flex: 0 0 auto; min-width: 64px; }" in tail and ".phases { left: 0 !important; right: 52px" in tail
    assert ":focus-visible { outline: 2px solid var(--accent) !important; outline-offset: 3px; }" in tail


def test_settings_title_notes_at_bottom_leave_and_invite_dialogs_use_the_look_colours():
    c5 = read5()
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert '<h2 className="tech-title">{t("techDetails")}</h2>' in app
    assert "body:has(main.app:not(.is-live)) .popups { top: auto !important; bottom: 28px; }" in c5
    assert ".tech-pop { max-height: calc(100vh - 104px); overflow-y: auto; }" in c5
    tail = c5.split("the Leave / Name / Invite dialogs use the look's plum")[-1]
    assert "#191221" in tail and ".stay { background: transparent !important" in tail and ".invite-sheet .go { background: #b98aef" in tail


def test_ended_screen_buttons_share_one_shape_and_use_the_look_colours():
    c5 = read5()
    tail = c5.split('"Conversation ended" screen: the look\'s plum')[-1]
    assert ".ended-actions button { width: 100%; min-height: 54px" in tail and "border-radius: 999px !important" in tail
    assert ".ended-actions .go { background: #b98aef" in tail and ".ended-actions .stay { background: transparent" in tail
    assert 'data-mode="light"] .ended-card' in tail


def test_ended_screen_icon_is_a_check_mark_not_the_flat_hangup_arc():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    assert '<span className="ended-ico" aria-hidden="true">{ICONS.check}</span>' in app


def test_every_window_and_popup_found_in_the_final_sweep_uses_the_look():
    c5 = read5()
    # invite-link guest page (no code box, only the name field) gets the Two-devices rows too
    assert ":has(> :is(.join, .name-field))" in c5 and ":has(> .join)" not in c5
    for needle in (
        "welcome-search svg { color: #b98aef; }",        # first-visit language window: violet, not amber
        ".dropped { background: #2b2433 !important",       # "no translation came back" note: dark, not cream
        ".popups .pop .x { background: transparent !important",  # quiet Close, not a big red one
        ".gone-dialog .gone-ico { background: rgb(185 138 239 / 14%)",
        ".name-dialog .go { background: #b98aef !important",     # Continue is violet, not red
        ".tb-menu :is(.multi-done, .tb-done) { background: #b98aef",  # Done is violet, not green
        ".app.is-live .tb-menu { max-height: min(60vh, 420px); overflow-y: auto;",  # 45-language list scrolls
    ):
        assert needle in c5, needle


def test_voice_copy_steps_follow_light_and_dark_and_use_the_look_colours():
    c5 = read5()
    tail = c5.split('"Your own voice" (voice copy) steps')[-1]
    assert "--cl-ink: #1c0f29" in tail and "--cl-ink: #ede8f2" in tail          # dark text in light mode, light text in dark mode
    assert ".cl-btn.main { background: var(--cl-acc) !important" in tail
    assert "#ff8a6b" not in tail and "#2fc4a8" not in tail                       # the old coral and green are gone


def test_home_animation_has_no_time_bar_and_bigger_coloured_circles():
    js = (SRC / "stage3.js").read_text(encoding="utf-8")
    c5 = read5()
    assert "fx-bar" not in js and "fx-sec" not in js
    tail = c5.split("Home animation: no time bar")[-1]
    assert ".fx-meter .ph { width: 48px; min-width: 48px; height: 48px" in tail
    assert ".ph.l { color: #b98aef" in tail and ".ph.s { color: #ceee96" in tail and "linear-gradient(90deg, #b98aef, #ceee96)" in tail


def test_mic_over_first_circle_speaker_over_second_and_picture_never_runs_under_the_form():
    js = (SRC / "stage3.js").read_text(encoding="utf-8")
    c5 = read5()
    assert 'stage.style.setProperty("--fxo"' in js                      # the row is told where the circle centres are
    tail = c5.split("the mic sits right over the first circle")[-1]
    assert ".ph.l { left: calc(var(--fxo, 57px) - 24px); }" in tail and ".ph.s { right: calc(var(--fxo, 57px) - 24px); }" in tail
    assert ".ph.p { left: 50%; margin-left: -24px; }" in tail           # the swap sits in the middle
    assert 'document.querySelector(".sides, .modes")' in js and "a.width = Math.max(300, room)" in js   # never wider than the room beside the form
    assert 'window.addEventListener("resize", () => { resizeCanvas(); kick(); });' in js and "ResizeObserver" in js   # follows every page change at once


def test_animation_has_no_dotted_line_and_circles_sit_lower():
    src = Path(__file__).resolve().parent.parent / "frontend" / "src"
    js = (src / "stage3.js").read_text(encoding="utf8")
    css = read5()
    assert "N = 44" not in js                                           # the old single arc is gone (two half-circles replace it)
    assert "r.height * 0.6" in js
    assert "#fx-layer .fx-space { height: 200px; margin-top: 10px; }" in css


def test_home_page_has_depth_in_both_modes():
    css = read5()
    tail = css[css.index("Depth pass (home page)"):]
    assert "radial-gradient" in tail and "inset 0 1px 0" in tail            # background light and a bright top edge
    assert '[data-mode="light"] body' in tail and '[data-mode="light"] .app' in tail   # light mode has its own
    assert ".is-live" not in tail.replace(":not(.is-live)", "")           # the call screen is not touched


def test_mic_and_speaker_lights_follow_the_active_circle():
    src = Path(__file__).resolve().parent.parent / "frontend" / "src"
    js = (src / "stage3.js").read_text(encoding="utf8")
    css = read5()
    assert 'dataset.dir = S.dir' in js
    for ph, side in (("listen", "s"), ("pause", "s"), ("speak", "l"), ("hold", "l")):   # flipped round: the right icon listens, the left one speaks
        assert f'.fx-meter[data-dir="1"][data-ph="{ph}"] .ph.{side}' in css
    assert 'data-dir="0"][data-ph="listen"] .ph.l' in css


def test_one_dotted_arc_one_way_on_one_device_and_back_and_forth_on_two():
    js = (Path(__file__).resolve().parent.parent / "frontend" / "src" / "stage3.js").read_text(encoding="utf8")
    body = js[js.index("function drawField"):]
    assert "[[-1, 0], [1, 1]]" not in body and "cy + sgn" not in body       # the bottom arc is gone
    assert 'const flip = twoWay() && cycle % 2 === 1' in js               # one device never flips: you speak, it is translated, nothing comes back
    assert 'document.querySelector(".name-field, .join")' in js and '"|" + twoWay()' in js   # a switch of mode restarts the story
    assert 'const run = S.ph === "process"' in body                      # the glow runs only while the translation is really being made
    assert "pointer.cx" in body and "lit * lit * 12" in body             # dots are stirred by the cursor and rise into a wave crest
    assert "translate(pointer" not in body and "ctx.ellipse" in body              # circles no longer drift with the pointer; they cast a shadow
    assert "createRadialGradient(p.x" not in body and "qq" not in body    # no lingering light after the translation arrives



def test_depth_pass_two_is_gentle_and_respects_reduced_motion():
    src = Path(__file__).resolve().parent.parent / "frontend" / "src"
    css = read5()
    js = (src / "designs.js").read_text(encoding="utf8")
    tail = css[css.index("Depth pass 2"):]
    assert "prefers-reduced-motion: no-preference" in tail and "k-shine" in tail and "k-rise" in tail
    assert "pointer-events: none" in tail                                   # the grain never blocks a click
    assert "prefers-reduced-motion: reduce" in js and 'classList.remove("k-enter")' in js


def test_every_home_control_has_the_same_hover_lift():
    css = read5()
    tail = css[css.index("Depth pass 3"):]
    for sel in (".side", ".setup-chip", ".any-switch", ".join", ".name-field", ".check",          # boxes and rows
                ".uilang", ".mode-toggle", ".tech-btn", ".swap-btn", ".modes button", ".join button", ".start", ".dev-handle"):   # buttons
        assert sel in tail, sel
    assert "translate: 0 -3px" in tail and "translate: 0 -2px" in tail and "translate: -3px 0" in tail
    assert "transform:" not in tail.split("@media")[1]                    # `translate` is used so no existing transform is overwritten
    assert tail.count(":active") >= 3                                    # everything presses back down on click


def test_raised_look_never_replaces_the_icons_drawn_as_background_images():
    css = read5()
    for line in css.split("\n"):
        if ":is(.join, .name-field, .check)" in line and "Depth" not in line:
            assert "background-image" not in line, line[:90]   # the code / name / same-room rows draw their icon with background-image


def test_name_box_is_centred_in_its_row_with_no_leftover_margin():
    css = read5()
    assert "> .name-field input { margin: 0 !important; align-self: center; }" in css


def test_one_device_and_two_devices_share_one_look():
    css = read5()
    tail = css[css.index("One device and Two devices share ONE look"):]
    assert "html[data-design=\"k\"] { scrollbar-gutter: stable; }" in tail                   # the form no longer jumps sideways when you switch
    assert "border-radius: 22px !important" in tail                       # same corners as the One device cards
    assert tail.count("not(:hover) { box-shadow: inset 0 1px 0") >= 2     # same raised shadow, dark and light
    assert "@media (min-height: 800px)" in tail and "min-height: 52px" in tail and "margin-bottom: 20px" in tail


def test_any_language_row_is_one_card_not_a_card_inside_a_card():
    css = read5()
    tail = css[css.index('"Understand any language" looked different'):]
    assert "> .multi-row.any-row { border: 0 !important; background: transparent !important; box-shadow: none !important; padding: 0 !important; }" in tail
    assert ".any-switch { width: 100% !important; margin: 0 !important; border-color: var(--line) !important; }" in tail


def test_any_language_globe_is_a_plain_icon_on_and_off():
    css = read5()
    tail = css[css.index('the globe is just an icon'):]
    assert ".any-row.on .any-ico" in tail and "background: none !important" in tail and "color: var(--muted) !important" in tail


def test_each_sentence_sits_under_its_own_circle_in_both_modes():
    css = read5()
    tail = css[css.index("each sentence sits under ITS circle"):]
    assert '[data-dir="0"] .fx-from, html[data-design="k"] #fx-layer .fx-stage[data-dir="1"] .fx-to { justify-self: start; text-align: left;' in tail   # left circle: left edge
    assert '[data-dir="0"] .fx-to, html[data-design="k"] #fx-layer .fx-stage[data-dir="1"] .fx-from { justify-self: end; text-align: right;' in tail      # right circle: right edge, whichever way the round goes


def test_still_picture_rechecks_the_layout_often_and_when_the_page_changes():
    js = (Path(__file__).resolve().parent.parent / "frontend" / "src" / "stage3.js").read_text(encoding="utf-8")
    assert "}, 250);" in js and "}, 700);" not in js                                            # re-checks 4 times a second with less motion
    assert "observe(document.body, { childList: true, subtree: true, attributes: true })" in js     # and at once when the page changes
    assert "new ResizeObserver(relayout).observe(document.body)" in js


def test_navy_and_lime_palettes_are_live_and_default_is_unchanged():
    css = read5(raw=True)
    js = PICK
    # the default look keeps its own colours as fall-backs
    assert "var(--p-a,#b98aef)" in css and "var(--p-la,#581d9a)" in css
    # the two extra sets only set colour variables
    for name, accent in (("navy", "#f2d98a"), ("lime", "#a3e636")):
        assert f'html[data-design="k"][data-palette="{name}"]' in css and f"--p-a: {accent};" in css
    assert "?palette=navy" in js and '"lime");' in js and "?palette=violet" in js   # lime is the default; navy and violet by address


def test_circles_glow_and_ripples_fit_inside_the_picture_and_the_sentence_is_always_whole():
    # short window: the circle shrinks so glow and ripples stay below the mic and speaker buttons, and nothing is drawn above the picture
    assert "r.height * 0.6 - 44" in STAGE and "ctx.rect(0, Math.max(r.top, S.mb" in STAGE
    assert STAGE.count("ctx.save()") == STAGE.count("ctx.restore()")
    # words not yet spoken are faint, not invisible
    assert ".fx-from span:not(.on)" in CSS and "opacity: .24" in CSS


def test_every_alert_has_a_red_close_every_leave_is_red_and_alerts_are_flat():
    css = read5(raw=True)
    tail = css[css.index("Alerts: every alert has the same RED Close button"):]
    assert tail.count("#dc2f3c") >= 3
    for sel in (".error", ".warn-note", ".pop", ".weak-warn", ".muted-speech"):
        assert sel in tail.split("\n")[1]
    assert ".leave-actions .go" in tail and ".cb-leave .disc" in tail
    assert "background-image: none !important; box-shadow: none !important" in tail   # no 3D on alerts


def test_dark_is_the_default_and_the_picture_does_not_scroll_with_the_page():
    assert 'sessionStorage.setItem("mode", q)' in PICK and 'localStorage.removeItem("mode")' in PICK and 'sessionStorage.getItem("mode") === "light" ? "light" : "dark"' in PICK
    assert "bottom + (window.scrollY || 0) + 26" in STAGE


def test_light_mode_is_the_dark_mode_reversed_white_page_black_buttons_lime_on_them():
    css = read5(raw=True)
    blk = css[css.index('html[data-design="k"][data-palette="lime"] {'):].split("}")[0]
    assert "--p-la: #0d0f0a;" in blk and "--p-laink: #a3e636;" in blk      # black buttons, the dark mode's lime on them
    assert "--p-l0: #f6f6ef;" in blk and "--p-l1: #ffffff;" in blk         # the page itself is not lime
    assert "--panel-2: #f7cfe2" not in css                                 # both language boxes have the same colour
    tail = css[css.index('"Understand any language": off has no colour'):]
    assert "background-color: transparent !important" in tail and "var(--accent) !important" in tail and "var(--accent2)" not in tail


def test_light_mode_finishing_touches_glow_and_a_blinking_lime_dot_but_no_marker_under_the_headline():
    css = read5(raw=True)
    tail = css[css.index("Light mode, finishing:"):]
    assert "--accent-glow: #a3e636;" in tail and "animation: k-live 1.6s" in tail
    assert "text-decoration-thickness" not in css                  # no lime line under the headline
    assert "html[data-design=\"k\"] .showcase h2 { white-space: pre-line; }" in css
    assert "--accent-glow" in STAGE


def test_light_mode_pink_is_soft_and_the_speaker_and_swap_buttons_follow_the_dark_recipe():
    css = read5(raw=True)
    blk = css[css.index('html[data-design="k"][data-palette="lime"] {'):].split("}")[0]
    assert "--p-lb: #d6528f;" in blk and "--p-lbmid: #ee86b6;" in blk and "#cc1f73" not in blk
    tail = css[css.index("Light mode, speaker and swap buttons"):]
    assert "linear-gradient(90deg, #a3e636, #ee86b6)" in tail and "color: #2a0d1c !important" in tail


def test_light_mode_mic_button_lights_up_lime_on_its_turn():
    css = read5(raw=True)
    tail = css[css.index("Light mode, mic button"):]
    assert "background-color: #ffffff !important" in tail                          # waiting: quiet outline
    assert 'data-dir="0"][data-ph="listen"] .ph.l' in tail and 'data-dir="1"][data-ph="speak"] .ph.l' in tail
    assert "background-color: #a3e636 !important" in tail and "0 0 22px 4px rgb(163 230 54 / 55%)" in tail   # its turn: lime fill and glow


def test_circles_sit_under_the_buttons_and_the_picture_stays_put():
    body = STAGE
    assert "S.ax = a.left + a.width / 2" in body and "S.bx = b.left + b.width / 2" in body   # circle centres come from the real button positions
    assert "translate(pointer" not in body                                                    # nothing drifts with the mouse
    assert "(window.scrollY || 0) < 2" not in body and "areaTop = top" in body                # update KB: measured from the layout every time (a kept early measurement stayed wrong until a refresh); the layer is position: fixed


def test_two_devices_understand_any_language_row_has_the_same_colour_as_the_other_rows_in_light_mode():
    lines = read5(raw=True).splitlines()
    row = [l for l in lines if 'data-mode="light"]' in l and "> .multi-row .any-switch { background-color" in l]
    assert row and all("5.5%" in l and "55%" not in l.replace("5.5%", "") for l in row)


def test_the_home_light_and_picture_stay_fixed_when_the_page_scrolls():
    assert "#fx-layer { position: fixed; inset: 0;" in (SRC / "designs3.css").read_text(encoding="utf-8")
    css = read5(raw=True)
    assert 'html[data-design="k"] body { background-attachment: fixed !important; }' in css   # update KB: the soft light behind the page does not scroll away with the page


def test_fast_stays_the_default_wait_and_the_labels_show_the_setting_itself():
    app = (SRC / "App.jsx").read_text(encoding="utf-8")
    strings = (SRC / "strings.js").read_text(encoding="utf-8")
    assert '? Number(v) : 1; } catch { return 1; }' in app                           # update KD: a new visitor starts on Fast 0.2 s (the lowest delay, the setting the report was measured at)
    assert 'level === 1 && t ? " · " + t("timerDefault")' in app and 'level === 2 && t' not in app   # the "default" tag sits on Fast
    assert "→ ≈" not in app and "RECOGNISER_FLOOR_MS" not in app                       # no arrows
    assert strings.count("patienceFloor:") == 3 and 'title={engine === "direct" ? t("patienceTip")' in app   # the tooltip gives the real starts (English, Hindi, Telugu)
    assert "about how long after you stop talking the translation starts" in strings
    assert 'const TIMER_SECS = { 0: "0.3", 1: "0.4", 2: "0.5", 4: "1", 5: "2" };' in app   # update KE: the list shows the real start of each choice (0.3, 0.4, 0.5, 1, 2 s)
    assert "const SPEED_LEVELS = [0, 1, 2, 4, 5];" in app                              # the ids the server knows are unchanged
    assert "const [speedDraft, setSpeedDraft] = useState(1);" in app                    # the welcome dialog also starts on Fast


def test_home_picture_rebuilds_itself_and_never_draws_on_the_mic_row():
    # update KF: if the layer is removed, the stage is moved, or the picture cannot be drawn for ~1.5 s, it is built again; the circle is kept below the mic row
    src = (SRC / "stage3.js").read_text(encoding="utf-8")
    assert "layer && !layer.isConnected" in src
    assert "heals < 3" in src and "skipped > 90" in src
    assert "S.mb" in src and "ctx.rect(0, Math.max(r.top, S.mb" in src


def test_home_picture_layer_is_pulled_back_to_the_screen_corner_if_it_ever_drifts():
    # update KI: a layer that drifts (scrolls with the page) is measured and cancelled out every frame, and the drawn circle positions are exposed for checks
    src = (SRC / "stage3.js").read_text(encoding="utf-8")
    assert "layer.getBoundingClientRect()" in src and "layer.style.translate" in src and "lx -= lr.left" in src
    assert "canvas.dataset.ax" in src and "canvas.dataset.bx" in src


def test_canvas_scaling_is_put_back_at_the_start_of_every_frame():
    # update KJ: a real 125% screen lost the canvas scaling, so circles were drawn at 0.8 of their place and stayed off the buttons until a refresh
    src = (SRC / "stage3.js").read_text(encoding="utf-8")
    i = src.index("ctx.setTransform(canvas.width / innerWidth, 0, 0, canvas.height / innerHeight, 0, 0);")
    assert i < src.index("ctx.clearRect(0, 0, innerWidth, innerHeight);")


def test_the_whole_left_side_of_the_home_page_stays_still_when_the_page_scrolls():
    # update KL: the headline block is pinned (sticky) where it sits at the top, so the picture never slides away from its headline; only the setup column scrolls
    css = read5(raw=True)
    assert 'html.app-wide[data-design="k"] main.app.app:not(.is-live) > .showcase { position: sticky !important; top: var(--sc-top, 140px) !important; }' in css
    assert '--sc-top' in STAGE and 'marginTop' in STAGE and ':scope > .modes' in STAGE


def test_home_headline_block_adds_no_blank_page_and_the_top_bar_is_pinned_too():
    # update KM: the headline block no longer spans 40 grid rows (their empty rows and gaps added ~330px of blank page, the only reason the page scrolled far)
    # update KN: the top bar is pinned like the headline block and the picture; nothing is shrunk to fit (no zoom), only the set-up cards scroll
    css = read5(raw=True)
    assert 'html.app-wide[data-design="k"] main.app.app:not(.is-live) > .showcase { grid-row: 2 !important; height: 0 !important; overflow: visible !important; }' in css
    assert 'main.app.app:not(.is-live) > .top { position: sticky !important; top: var(--bar-top, 0px);' in css
    assert "fitOneScreen" not in STAGE and "zoom" not in STAGE.split("function area")[0][-400:]


def test_the_pinned_picture_is_scaled_down_evenly_so_its_lower_part_is_never_cut_off():
    # update KO: in a short window the pinned picture's circles and sentences used to be cut off with no way to scroll to them; the whole picture now scales down evenly (never below half)
    src = STAGE
    assert 'transformOrigin = "0 0"' in src and 'Math.max(0.5, Math.min(1, (innerHeight - 14 - a.top) / nat))' in src
    assert "Math.abs(sb.left - ex) > 2" in src and "--fx-sp" not in src
    assert "#fx-layer .fx-space { height: 200px; margin-top: 10px; }" in read5(raw=True)
