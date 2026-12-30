"""The schema page is drawn from the models, so a change to a table must draw it again."""

from scripts import export_schema_docs


def test_the_schema_page_is_up_to_date():
    assert export_schema_docs.TARGET.read_text() == export_schema_docs.page(), "run: make schema-docs"
