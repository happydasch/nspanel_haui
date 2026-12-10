"""Select popup: what the selection callback receives when an entry is tapped."""

from support.page_app import PageApp

from custom_components.nspanel_haui.haui.abstract.haui_panel import HAUIPanel
from custom_components.nspanel_haui.haui.page.select import SelectPage

_PAGE_ID = SelectPage.DESCRIPTOR.page_id

# Distinct theme values, so a command says which one a widget was given.
_COLORS = {"component_active": 11, "component_accent": 22, "background": 33}


class _Device:
    is_portrait = False
    device_info = {}

    def get(self, key, default=None):
        return {}.get(key, default)


class _DeviceConfig:
    def get_panels(self, show_in_navigation):
        return ["panel_a", "panel_b"]


class _Navigation:
    def __init__(self):
        self.closed = 0

    def close_panel(self):
        self.closed += 1


class _App:
    def __init__(self):
        self.device = _Device()
        self.device_config = _DeviceConfig()
        self.controller = {"navigation": _Navigation()}
        self.timers = []
        self.cancelled = []

    def log(self, msg, **kwargs):
        pass

    def run_in(self, callback, delay, **kwargs):
        self.timers.append(callback)
        return "timer"

    def cancel_timer(self, handle):
        self.cancelled.append(handle)


class _Panel:
    id = "panel-id"

    def __init__(self, config):
        self.config = config

    def get(self, key, default=None):
        return self.config.get(key, default)

    def get_type(self):
        return "select"

    def get_title(self, default=""):
        return self.config.get("title", default)


def _select_page(**panel_config):
    app = _App()
    page = SelectPage(app, {"page_id": _PAGE_ID})
    page.cmds = []
    page.send_cmd = page.cmds.append
    page.get_color = lambda key: _COLORS.get(key, 0)
    page._auto_assign_fncs = lambda panel: None
    selections = []
    page.set_panel(_Panel({"selection_callback_fnc": selections.append, **panel_config}))
    return page, selections


def test_tapping_selected_entry_reports_it_again():
    page, selections = _select_page(items=["low", "auto", "high"], selected="auto")

    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_2)

    assert selections == ["auto"]
    assert page.app.controller["navigation"].closed == 1


def test_tapping_other_entry_reports_it():
    page, selections = _select_page(items=["low", "auto", "high"], selected="auto")

    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_3)

    assert selections == ["high"]


def test_a_single_choice_fills_the_entry_in_force_like_a_picked_room():
    """One list, one mark: the chosen entry is filled, not merely coloured text.

    A single choice closes on the tap, so the fill is what an entry shows when the
    list is opened again - and it is the mark a multiple choice makes meanwhile.
    """
    page, _selections = _select_page(items=["low", "auto", "high"], selected="auto")

    assert "bSel2.bco=22" in page.cmds, "the entry in force is filled with the accent colour"
    assert "bSel2.pco=33" in page.cmds, "its text takes the page background, so it stays readable"
    assert "bSel1.bco=33" in page.cmds, "an unchosen row keeps the page background"
    assert "bSel1.pco=11" in page.cmds


def test_a_multiple_selection_is_reported_once_its_delay_ends():
    page, selections = _select_page(
        items=["Kitchen", "Office", "Bath"], selected=["Kitchen"], multiple=True
    )
    timers = []
    page.app.run_in = lambda callback, delay, **kwargs: timers.append(callback) or "timer"
    page.app.cancel_timer = lambda handle: None

    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_2)
    assert selections == []

    timers[-1]({})
    assert selections == [["Kitchen", "Office"]]


def test_a_confirming_list_marks_its_picks_and_counts_them():
    """A list that waits for the check button shows what is picked meanwhile."""
    page, selections = _select_page(
        title="Rooms",
        items=["Kitchen", "Office", "Bath"],
        multiple=True,
        confirm=True,
    )

    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_1)
    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_3)

    # Taps only mark rows: the pick is applied by the check button.
    assert selections == []
    assert page.app.timers == []
    assert "bSel1.bco=22" in page.cmds, "a picked row is filled with the accent colour"
    assert "bSel1.pco=33" in page.cmds, "its text takes the page background, so it stays readable"
    assert "bSel2.bco=33" in page.cmds, "an unpicked row keeps the page background"
    assert 'tTitle.txt="Rooms (2)"' in page.cmds


def test_the_check_button_applies_the_pick_and_closes_the_list():
    page, selections = _select_page(
        title="Rooms", items=["Kitchen", "Office", "Bath"], multiple=True, confirm=True
    )
    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_1)
    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_2)

    page.callback_function_component(page.FNC_BTN_L_SEC, "confirm")

    assert selections == [["Kitchen", "Office"]]
    assert page.app.controller["navigation"].closed == 1


def test_a_confirming_list_keeps_a_way_out_beside_the_check_button():
    """The check takes the free left slot, never the close button of the popup.

    A device with one navigation panel hides the previous/next buttons, so the
    close button in the right slot is the only way out of a popup; a check
    button in that slot would trap the user in the list.
    """
    app = PageApp({})
    app.device_config.get_panels = lambda nav_only: ["home"]
    panel = HAUIPanel(app, {"type": "select", "key": "popup_select", "show_in_navigation": False})
    panel.apply_kwargs(
        {
            "title": "Rooms",
            "items": ["Kitchen", "Office"],
            "multiple": True,
            "confirm": True,
            "selection_callback_fnc": lambda _selection: None,
        }
    )

    page = SelectPage(app, {"page_id": _PAGE_ID})
    page.set_panel(panel)

    functions = page.get_function_components()
    header = (page.FNC_BTN_L_PRI, page.FNC_BTN_L_SEC, page.FNC_BTN_R_PRI, page.FNC_BTN_R_SEC)
    shown = {
        functions[slot]["fnc_name"]
        for slot in header
        if (functions[slot].get("fnc_args") or {}).get("visible")
    }
    assert shown == {"confirm", "nav_up", "nav_close"}


def test_leaving_a_confirming_list_keeps_the_pick_to_itself():
    """Back cancels: closing the list must not start a clean nobody confirmed."""
    page, selections = _select_page(
        title="Rooms", items=["Kitchen", "Office"], multiple=True, confirm=True
    )
    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_1)

    page.stop_panel(page.panel)

    assert selections == []
    assert page.app.controller["navigation"].closed == 0


def test_a_confirming_list_marks_nothing_before_a_pick():
    page, _selections = _select_page(
        title="Rooms", items=["Kitchen", "Office"], multiple=True, confirm=True
    )

    assert 'tTitle.txt="Rooms"' in page.cmds
    assert "bSel1.bco=33" in page.cmds


def test_a_select_popup_does_not_inherit_the_previous_popups_options():
    """Media's group popup (multiple) and then its source popup (single) on one page."""
    page, _selections = _select_page(
        items=["Kitchen", "Office"], selected=["Kitchen"], multiple=True
    )
    page._current_page = 1

    page.set_panel(_Panel({"items": ["Radio 1", "Radio 2"], "selected": "Radio 1"}))

    assert page._multiple is False
    assert page._selected == "Radio 1"
    assert 'bSel1.txt="Radio 1"' in page.cmds


def test_long_selection_label_is_shortened_without_changing_selected_value():
    label = "Laundry cycle complete: remove the clothes now"
    page, selections = _select_page(items=[{"value": "notification-1", "name": label}])

    command = next(cmd for cmd in page.cmds if cmd.startswith("bSel1.txt="))
    assert command.endswith('.."')
    assert label not in command

    page.callback_select(None, SelectPage.COMPONENTS.btn_sel_1)

    assert selections == ["notification-1"]
