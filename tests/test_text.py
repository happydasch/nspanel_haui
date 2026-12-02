"""Tests for display text translation lookup."""

from custom_components.nspanel_haui.haui.utils import text
from custom_components.nspanel_haui.haui.utils.text import get_translation


def test_untranslated_text_falls_back_to_english(monkeypatch):
    monkeypatch.setitem(
        text._TRANSLATION_CACHE, "xx", {"text": {"Keypad font size": "", "Close": "Zu"}}
    )

    assert get_translation("Keypad font size", "xx") == "Keypad font size"
    assert get_translation("Close", "xx") == "Zu"


def test_parse_notification_text_preserves_manual_line_breaks():
    """Notification bodies are free text (issue #49).

    parse_icon() used to be applied to the message and collapsed every
    \\n into a single line; the 0.4 replacement must leave plain text,
    including embedded line breaks, untouched.
    """
    message = "First line\nSecond line"
    assert text.parse_notification_text(message) == message
    assert text.parse_notification_text("plain text") == "plain text"
    assert text.parse_notification_text("\n") == "\n"
    assert text.parse_notification_text("") == ""


BOX = text.TextBox(284, 170, 2, 150)  # the notify page's tText in landscape


def _lines(page):
    return page.split("\n")


def test_font_metrics_come_from_the_display_fonts():
    assert text.text_width("i", 1) < text.text_width("W", 1)
    assert text.text_width("Wi", 1) == text.text_width("W", 1) + text.text_width("i", 1)
    assert text.text_width("Ż", 3) > text.text_width("Ż", 1)
    # Polish and German letters have glyphs of their own, narrower than the fallback.
    assert all(0 < text.text_width(char, 1) < 24 for char in "łżśäöüß")


def test_glyphless_characters_count_as_wide_as_the_line_is_high():
    # Icons (U+E000+) are square; a character the font lacks must not overflow.
    assert text.text_width("\ue334", 1) == 24
    assert text.text_width("€", 2) == 32


def test_fit_line_cuts_where_the_box_overflows():
    """A clipped value is not passed off as a whole one."""
    box = text.TextBox(120, 30, 2, 200)
    wide = "W" * 40

    assert text.fit_line(["short"], 1, box) == "short"
    cut = text.fit_line([wide], 1, box)
    assert cut.endswith(".."), "the cut is marked"
    assert text.text_width(cut, 1) <= box.width - 2 * box.border


def test_fit_line_without_a_suffix_is_only_the_window():
    """Scrolling text is cut to what the widget shows, with no ellipsis to scroll past."""
    box = text.TextBox(120, 30, 2, 200)
    window = text.fit_line(["W" * 40], 1, box, suffix="")

    assert not window.endswith(".")
    assert 0 < len(window) < 40
    assert text.text_width(window, 1) <= box.width - 2 * box.border


def test_fit_line_leaves_no_more_than_the_widget_stores():
    box = text.TextBox(1000, 30, 2, 10)  # room for the line, room for 10 bytes only
    assert text.fit_line(["W" * 40], 1, box, suffix="") == "W" * 10


def test_fit_text_empty():
    assert text.fit_text("", 1, BOX) == []
    assert text.fit_text("   ", 1, BOX) == []


def test_fit_text_short_message_is_one_line():
    assert text.fit_text("short message", 1, BOX) == ["short message"]


def test_fit_text_keeps_line_breaks():
    assert text.fit_text("line1\r\nline2", 1, BOX) == ["line1\nline2"]


def test_fit_text_wraps_by_pixel_width_at_word_boundaries():
    message = "The washing machine has finished. Please empty it before the clothes get wrinkled."
    (page,) = text.fit_text(message, 1, BOX)
    lines = _lines(page)
    assert len(lines) > 1
    assert all(text.text_width(line, 1) <= BOX.width - 2 * BOX.border for line in lines)
    # Words are never split, and nothing is lost.
    assert " ".join(lines) == message


def test_fit_text_page_holds_the_lines_the_box_is_tall():
    message = "\n".join(f"line {i}" for i in range(20))
    pages = text.fit_text(message, 2, BOX)
    # 32 px lines in 170 - 2 * 2 px: five per page.
    assert [len(_lines(page)) for page in pages] == [5, 5, 5, 5]


def test_fit_text_page_respects_the_widget_text_length():
    box = text.TextBox(426, 300, 2, 60)
    pages = text.fit_text("word " * 60, 1, box)
    for page in pages:
        assert len(page.encode("utf-8")) + page.count("\n") <= box.max_len


def test_fit_text_breaks_a_word_wider_than_the_line():
    pages = text.fit_text("A" * 60, 3, BOX)
    lines = [line for page in pages for line in _lines(page)]
    assert "".join(lines) == "A" * 60
    assert all(text.text_width(line, 3) <= BOX.width - 2 * BOX.border for line in lines)


def test_fit_text_drops_a_blank_line_at_the_top_of_a_page():
    message = "\n".join(["one", "two", "three", "four", "five", "", "six"])
    assert text.fit_text(message, 2, BOX) == ["one\ntwo\nthree\nfour\nfive", "six"]


def test_fit_text_auto_picks_the_largest_font_that_holds_one_page():
    font, pages = text.fit_text_auto("short message", BOX)

    assert font == text.AUTO_FONTS[0]
    assert pages == ["short message"]


def test_fit_text_auto_keeps_the_smallest_font_and_its_pages():
    """A text no font holds on one page is the caller's to page or cut."""
    message = "\n".join(f"line {i}" for i in range(20))
    font, pages = text.fit_text_auto(message, BOX)

    assert font == text.AUTO_FONTS[-1]
    assert pages == text.fit_text(message, text.AUTO_FONTS[-1], BOX)
    assert len(pages) > 1


def test_strip_markdown_removes_github_formatting():
    body = (
        "## NSPanel HAUI 0.4.5\n"
        "\n"
        "This release adds **live preview** and _editable_ popups.\n"
        "\n"
        "- **New:** [`virtual_panel`](https://example/x) fixes\n"
        "- [ ] unchecked task\n"
        "> quoted note\n"
        "---\n"
        "![screenshot](https://example/i.png)\n"
        "Use `snake_case` and <https://example.com>.\n"
        "<!-- hidden -->\n"
    )
    assert text.strip_markdown(body) == (
        "NSPanel HAUI 0.4.5\n"
        "\n"
        "This release adds live preview and editable popups.\n"
        "\n"
        "New: virtual_panel fixes\n"
        "unchecked task\n"
        "quoted note\n"
        "\n"
        "screenshot\n"
        "Use snake_case and https://example.com."
    )


def test_strip_markdown_leaves_plain_text_alone():
    assert text.strip_markdown("") == ""
    plain = "A plain note, 0.4.5: no markers."
    assert text.strip_markdown(plain) == plain
