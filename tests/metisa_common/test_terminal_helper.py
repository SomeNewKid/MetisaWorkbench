"""Test stripping terminal controls from display text."""

from __future__ import annotations

import pytest

from metisa_common.terminal_helper import strip_terminal_controls


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param("", "", id="empty"),
        pytest.param(
            "  Café \u4e2d\u6587 \U0001f600  ",
            "  Café \u4e2d\u6587 \U0001f600  ",
            id="unicode",
        ),
        pytest.param(
            "\r\nfirst\n\r\nsecond\r\n", "\nfirst\n\nsecond\n", id="line-breaks"
        ),
        pytest.param("\x1b[31mFirst\x1b[0m\r\nSecond\x07", "First\nSecond", id="color"),
        pytest.param(
            "before\x1b[2J\x1b[1;1Hafter", "beforeafter", id="screen-and-cursor"
        ),
        pytest.param("before\x9b2Jafter", "beforeafter", id="c1-csi"),
        pytest.param(
            "before\x1b]0;hidden title\x07after", "beforeafter", id="osc-bell"
        ),
        pytest.param("before\x9d0;hidden title\x9cafter", "beforeafter", id="c1-osc"),
        pytest.param(
            "\x1b]8;;https://example.com\x1b\\link text\x1b]8;;\x1b\\",
            "link text",
            id="osc-hyperlink",
        ),
        pytest.param(
            "before\x1bPprivate\x1b\\after", "beforeafter", id="control-string"
        ),
        pytest.param("before\x1b(BA\x1b7fter", "beforeAfter", id="other-escapes"),
        pytest.param(
            "a\x00b\x07c\x08d\te\rf\x7fg\x85h\x9ci",
            "abcdefghi",
            id="standalone-controls",
        ),
        pytest.param(
            "before\x1b]unfinished\nnext\x1b", "beforeunfinished\nnext", id="incomplete"
        ),
    ],
)
def test_strip_terminal_controls(value: str, expected: str) -> None:
    assert strip_terminal_controls(value) == expected
