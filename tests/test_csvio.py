import pytest

from docbridge.csvio import TEMPLATE_HEADERS, CsvError, read_csv, write_csv, write_template


def test_reads_semicolon_utf8_with_bom(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes("\ufeffpasta;nome\r\n01234567000100;Alteração.pdf\r\n".encode("utf-8"))
    data = read_csv(path)
    assert data.headers == ["pasta", "nome"]
    assert data.rows == [{"pasta": "01234567000100", "nome": "Alteração.pdf"}]
    assert data.delimiter == ";"
    assert data.encoding == "utf-8-sig"
    assert len(data.sha256) == 64


def test_reads_comma_cp1252(tmp_path):
    path = tmp_path / "a.csv"
    path.write_bytes("pasta,nome\n1,Cotação.pdf\n".encode("cp1252"))
    data = read_csv(path)
    assert data.delimiter == ","
    assert data.encoding == "cp1252"
    assert data.rows[0]["nome"] == "Cotação.pdf"


def test_skips_blank_lines_and_pads_short_rows(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a;b;c\n1;2\n\n;;\n4;5;6\n", encoding="utf-8")
    data = read_csv(path)
    assert data.rows == [{"a": "1", "b": "2", "c": ""}, {"a": "4", "b": "5", "c": "6"}]


def test_empty_file_is_rejected(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(CsvError, match="vazio"):
        read_csv(path)


def test_header_with_blank_column_is_rejected(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a;;c\n1;2;3\n", encoding="utf-8")
    with pytest.raises(CsvError, match="sem nome"):
        read_csv(path)


def test_header_with_repeated_column_is_rejected(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("a;b;a\n1;2;3\n", encoding="utf-8")
    with pytest.raises(CsvError, match="repetidas: a"):
        read_csv(path)


def test_write_csv_uses_semicolon_and_bom(tmp_path):
    path = tmp_path / "out.csv"
    n = write_csv(path, ["x", "y"], [[1, None], ["a;b", "c"]])
    assert n == 2
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert raw.decode("utf-8-sig").splitlines() == ["x;y", "1;", '"a;b";c']


def test_template_roundtrip_keeps_leading_zero(tmp_path):
    path = tmp_path / "modelo.csv"
    write_template(path)
    data = read_csv(path)
    assert data.headers == TEMPLATE_HEADERS
    assert data.headers[:3] == ["pasta", "caminho_arquivo", "nome_arquivo"]
    assert data.rows[0]["pasta"] == "01234567000100"
