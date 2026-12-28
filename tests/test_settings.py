"""Tests for reading settings.toml. A typo there should give a clear message, never a crash."""
import re

import pytest

from core.settings import NUMBER, ROOT, TEXT, WHOLE_NUMBER, SettingsError, load_settings
from settings_schema import SCHEMA

REAL = (ROOT / "settings.toml").read_text(encoding="utf-8")


def write(tmp_path, text):
    p = tmp_path / "settings.toml"
    p.write_text(text, encoding="utf-8")
    return p


def test_shipped_settings_file_is_valid():
    """If this fails, settings.toml has a typo or is missing a setting the app needs."""
    assert load_settings(schema=SCHEMA)["app"]["name"]


def test_typo_names_the_line(tmp_path):
    p = write(tmp_path, '[app]\nname = "Demo"\ntagline "missing equals sign"\n')
    with pytest.raises(SettingsError, match="line 3") as e:
        load_settings(p)
    assert 'tagline "missing equals sign"' in str(e.value)   # the bad line is shown


def test_missing_setting_is_named(tmp_path):
    text = re.sub(r"(?m)^name\s*=.*\n", "", REAL, count=1)    # delete the app's name
    with pytest.raises(SettingsError, match="missing the setting `name`"):
        load_settings(write(tmp_path, text), SCHEMA)


def test_wrong_kind_of_value_is_named(tmp_path):
    text = re.sub(r"(?m)^name\s*=.*$", "name = 5", REAL, count=1)
    with pytest.raises(SettingsError, match="`name`.*text in quotes"):
        load_settings(write(tmp_path, text), SCHEMA)


def test_number_in_quotes_is_caught(tmp_path):
    p = write(tmp_path, '[rules]\nrate = "0.02"\nmonths = 6.5\n')
    with pytest.raises(SettingsError, match=r"line 2.*`rate`.*number without quotes"):
        load_settings(p, {"rules": {"rate": NUMBER}})
    with pytest.raises(SettingsError, match=r"`months`.*whole number"):
        load_settings(p, {"rules": {"months": WHOLE_NUMBER}})


def test_missing_section_and_optional_settings(tmp_path):
    p = write(tmp_path, '[app]\nname = "Demo"\n')
    with pytest.raises(SettingsError, match=r"missing the section \[rules\]"):
        load_settings(p, {"app": {"name": TEXT}, "rules": {"rate": NUMBER}})
    assert load_settings(p, {"app": {"name": TEXT, "welcome?": TEXT}, "about?": {"team": TEXT}})
