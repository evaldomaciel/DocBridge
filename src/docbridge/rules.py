"""Valores da edição após publicar: padrão da carga + regras de classificação (de-para)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Iterable

from docbridge.dates import fmt_br, parse_date

ATTRIBUTES: dict[str, str] = {
    "documentTypeId": "Tipo de documento",
    "topicId": "Assunto",
    "additionalComments": "Comentário adicional",
    "versionDescription": "Descrição da versão",
    "keyWord": "Palavras-chave",
    "validationStartDate": "Início de validade",
}
INT_ATTRIBUTES = {"topicId"}


@dataclass(frozen=True)
class Rule:
    column: str
    equals: str
    attribute: str
    value: str | int

    def __post_init__(self) -> None:
        if self.attribute not in ATTRIBUTES:
            raise ValueError(f"Atributo não suportado: {self.attribute}")


@dataclass
class EditOptions:
    defaults: dict[str, str | int] = field(default_factory=dict)
    rules: list[Rule] = field(default_factory=list)

    def __post_init__(self) -> None:
        invalid = [k for k in self.defaults if k not in ATTRIBUTES]
        if invalid:
            raise ValueError(f"Atributos não suportados: {', '.join(invalid)}")

    def to_json(self) -> str:
        return json.dumps({"defaults": self.defaults, "rules": [asdict(r) for r in self.rules]}, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "EditOptions":
        data = json.loads(text)
        return cls(defaults=data["defaults"], rules=[Rule(**r) for r in data["rules"]])


def rule_matches(rule: Rule, row: dict[str, str]) -> bool:
    return row.get(rule.column, "").strip().casefold() == str(rule.equals).strip().casefold()


def resolve_edit_values(row: dict[str, str], options: EditOptions, expiration_column: str | None = None) -> dict:
    values: dict = {k: v for k, v in options.defaults.items() if v not in ("", None)}
    decided: set[str] = set()
    for rule in options.rules:
        if rule.attribute in decided:
            continue
        if rule_matches(rule, row):
            values[rule.attribute] = rule.value
            decided.add(rule.attribute)
    for key in INT_ATTRIBUTES & values.keys():
        values[key] = int(values[key])
    if expiration_column:
        expiration = parse_date(row.get(expiration_column, ""))
        if expiration is not None:
            values["expirationDate"] = fmt_br(expiration)
    return values


def count_rule_hits(rows: Iterable[dict[str, str]], options: EditOptions) -> list[int]:
    rows = list(rows)
    return [sum(1 for row in rows if rule_matches(rule, row)) for rule in options.rules]
