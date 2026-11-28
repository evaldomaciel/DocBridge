import unicodedata
from datetime import date

import pytest

from docbridge.dates import fmt_br, parse_date
from docbridge.names import allocate_name, name_key, with_suffix


def test_name_key_ignores_case_and_trailing_spaces_and_dots():
    assert name_key("Contrato.PDF ") == name_key("contrato.pdf")
    assert name_key("Contrato.pdf.") == name_key("contrato.pdf")


def test_name_key_normalizes_unicode():
    composed = "Alteração.pdf"
    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    assert name_key(composed) == name_key(decomposed)


def test_with_suffix():
    assert with_suffix("Contrato.pdf", 2) == "Contrato (2).pdf"
    assert with_suffix("OC 184 - Lona.pdf", 3) == "OC 184 - Lona (3).pdf"
    assert with_suffix("LEIAME", 2) == "LEIAME (2)"
    assert with_suffix(".env", 2) == ".env (2)"


def test_allocate_name_sequence():
    taken: set[str] = set()
    assert allocate_name("a.pdf", taken) == "a.pdf"
    assert allocate_name("A.PDF", taken) == "A (2).PDF"
    assert allocate_name("a.pdf", taken) == "a (3).pdf"
    assert name_key("a (3).pdf") in taken


@pytest.mark.parametrize(
    "text",
    ["31/12/2030", "2030-12-31", "2030-12-31 00:00:00", "2030-12-31 00:00:00.000", "2030-12-31T00:00:00"],
)
def test_parse_date_accepts_supported_formats(text):
    assert parse_date(text) == date(2030, 12, 31)


def test_parse_date_blank_is_none():
    assert parse_date("   ") is None


def test_parse_date_invalid_raises():
    with pytest.raises(ValueError):
        parse_date("31-12-2030")


def test_fmt_br():
    assert fmt_br(date(2026, 11, 27)) == "27/11/2026"
