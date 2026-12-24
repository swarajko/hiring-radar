from hiring_radar.agent import ITEM_ID, simplify_schema


def test_simplify_schema_collapses_optional_string():
    schema = {
        "type": "object",
        "properties": {
            "month": {"anyOf": [{"type": "string"}, {"type": "null"}],
                      "default": None, "title": "Month"},
            "limit": {"type": "integer", "default": 5, "title": "Limit"},
        },
    }
    out = simplify_schema(schema)
    assert out["properties"]["month"] == {"type": "string"}
    assert out["properties"]["limit"] == {"type": "integer"}


def test_item_ids_are_extracted_from_links():
    text = "See https://news.ycombinator.com/item?id=123 and [x](https://news.ycombinator.com/item?id=456)."
    assert ITEM_ID.findall(text) == ["123", "456"]