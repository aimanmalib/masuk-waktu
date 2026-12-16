"""The parser behind zones.json, on small pieces of JAKIM's markup. No network."""

import importlib.util
from pathlib import Path

import pytest

from masuk_waktu.settings import config

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "import_zones.py"
spec = importlib.util.spec_from_file_location("import_zones", SCRIPT)
import_zones = importlib.util.module_from_spec(spec)
spec.loader.exec_module(import_zones)

RULES = config("jakim")["zones_page"]
PAGE = """<select><option value=''>Pilih</option>
<optgroup label="Johor"><option value='JHR02' class='hs'>JHR02 - Johor Bahru, Kulai</option>
<option value='JHR01' class='hs'>JHR01 - Pulau Aur dan Pulau Pemanggil </option></optgroup>
<optgroup label="Melaka"><option value='MLK01'>MLK01 - SELURUH NEGERI MELAKA</option></optgroup></select>"""


@pytest.mark.parametrize(
    ("text", "places"),
    [
        ("Pulau Aur dan Pulau Pemanggil", ["Pulau Aur", "Pulau Pemanggil"]),
        ("Kuala Kangsar, Sg. Siput , Ipoh", ["Kuala Kangsar", "Sg. Siput", "Ipoh"]),
        ("Pokok Sena (Daerah Kecil)", ["Pokok Sena"]),
        ("Gua Musang (Daerah Galas Dan Bertam), Jeli", ["Gua Musang", "Daerah Galas", "Bertam", "Jeli"]),
        ("Daerah Rompin, (Mukim Rompin, Mukim Endau)", ["Daerah Rompin", "Mukim Rompin", "Mukim Endau"]),
        ("Balong, Bahagian Tawau (Barat)", ["Balong", "Bahagian Tawau", "Bahagian Tawau (Barat)"]),
        ("SELURUH NEGERI MELAKA", ["Melaka"]),
        ("Zon Khas (Kampung Patarikan)", ["Kampung Patarikan"]),
        ("Pandan, Dalat", ["Pandan", "Dalat"]),
    ],
)
def test_split_places(text, places):
    assert import_zones.split_places(text, RULES) == places


def test_parse_keeps_state_and_text_and_sorts_by_code():
    zones = import_zones.parse_zones(PAGE, RULES | {"expected_zones": 3})
    assert [(zone["code"], zone["state"]) for zone in zones] == [
        ("JHR01", "Johor"),
        ("JHR02", "Johor"),
        ("MLK01", "Melaka"),
    ]
    assert zones[2]["text"] == "SELURUH NEGERI MELAKA"


def test_a_page_with_missing_zones_is_refused():
    with pytest.raises(ValueError, match="expected 60 zones, found 3"):
        import_zones.parse_zones(PAGE, RULES)
