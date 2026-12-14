"""MakeMKV minimum title length: setting, env mapping, and per-job scan value."""
from __future__ import annotations

from unittest.mock import patch

import pytest

from core import settings
from core.disc import scanned_min_title_length
from core.env_settings import ENV_SETTINGS


@pytest.mark.parametrize(
    "stored, expected",
    [
        (None, 120),        # unset -> MakeMKV's default
        (0, 0),
        (300, 300),
        (-5, 0),            # clamped
        (99999, 3600),      # clamped
        ("junk", 120),      # unparseable -> default
    ],
)
def test_get_makemkv_min_title_length(stored, expected):
    data = {} if stored is None else {"makemkv_min_title_length": stored}
    with patch("core.settings.load_settings", return_value=data):
        assert settings.get_makemkv_min_title_length() == expected


def test_default_settings_include_120():
    assert settings._default_settings()["makemkv_min_title_length"] == 120


def test_setting_is_persistable():
    assert "makemkv_min_title_length" in settings._KNOWN_TOP_LEVEL


def test_env_var_maps_to_setting():
    by_env = {e.env: e for e in ENV_SETTINGS}
    assert by_env["MKVAUTO_MIN_TITLE_LENGTH"].path == "makemkv_min_title_length"
    assert by_env["MKVAUTO_MIN_TITLE_LENGTH"].parse("90") == 90


@pytest.mark.parametrize(
    "payload, expected",
    [
        (None, 0),
        ({}, 0),                                    # legacy job: scanned with 0
        ({"makemkv_min_title_length": 120}, 120),
        ({"makemkv_min_title_length": "60"}, 60),
        ({"makemkv_min_title_length": "x"}, 0),
    ],
)
def test_scanned_min_title_length(payload, expected):
    assert scanned_min_title_length(payload) == expected
