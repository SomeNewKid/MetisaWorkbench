from collections.abc import Iterator

import pytest
from presidio_analyzer import AnalyzerEngine, PatternRecognizer
from presidio_analyzer.nlp_engine import NoOpNlpEngine

from metisa_entity_guard import _anonymize


@pytest.fixture
def model_free_analyzer(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    monkeypatch.delenv("METISA_ENTITY_GUARD_EXCLUDED_ENTITIES", raising=False)

    def _create_analyzer() -> AnalyzerEngine:
        nlp_engine = NoOpNlpEngine(
            models=[{"lang_code": "en", "model_name": ""}],
        )
        return AnalyzerEngine(nlp_engine=nlp_engine)

    _anonymize._get_analyzer.cache_clear()
    _anonymize._get_anonymizer_engine.cache_clear()

    monkeypatch.setattr(
        _anonymize,
        "AnalyzerEngine",
        _create_analyzer,
    )

    try:
        yield
    finally:
        _anonymize._get_analyzer.cache_clear()
        _anonymize._get_anonymizer_engine.cache_clear()


@pytest.mark.parametrize(
    ("excluded", "expected_name"),
    [
        (None, "<PERSON>"),
        ("", "<PERSON>"),
        ("PERSON", "Christopher Lee"),
        (" person , PHONE_NUMBER ", "Christopher Lee"),
    ],
)
def test_person_exclusion_preserves_email_redaction(
    model_free_analyzer: None,
    monkeypatch: pytest.MonkeyPatch,
    excluded: str | None,
    expected_name: str,
) -> None:
    if excluded is not None:
        monkeypatch.setenv("METISA_ENTITY_GUARD_EXCLUDED_ENTITIES", excluded)

    # Supply a deterministic name match without loading the spaCy model.
    recognizer = PatternRecognizer(
        supported_entity="PERSON",
        deny_list=["Christopher Lee"],
    )
    analyzer = _anonymize._get_analyzer()
    analyzer.registry.add_recognizer(recognizer)

    actual = _anonymize.anonymize("Christopher Lee at actor@example.com")

    assert actual == f"{expected_name} at <EMAIL_ADDRESS>"


def test_all_requested_entities_excluded(
    model_free_analyzer: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "METISA_ENTITY_GUARD_EXCLUDED_ENTITIES", "EMAIL_ADDRESS, COARSE_NUMBER"
    )
    text = "Contact actor@example.com about 12345678."
    actual = _anonymize.anonymize(text, entities=["EMAIL_ADDRESS", "COARSE_NUMBER"])
    assert actual == text


def test_anonymize_includes_coarse_numbers_by_default(
    model_free_analyzer: None,
) -> None:
    actual = _anonymize.anonymize("Reference: 12345678.")

    assert actual == "Reference: <COARSE_NUMBER>."


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Reference: My phone number is 9332 1234.",
            "Reference: My phone number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My phone number is +61 9332 1234.",
            "Reference: My phone number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: Our ABN is 50 110 219 460.",
            "Reference: Our ABN is <COARSE_NUMBER>.",
        ),
        (
            "Reference: Our ABN is 50110219460.",
            "Reference: Our ABN is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My tax file number is 333-333-333.",
            "Reference: My tax file number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My tax file number is 333 333 333.",
            "Reference: My tax file number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My tax file number is 333333333.",
            "Reference: My tax file number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My Medicare number is 2428 77813 2.",
            "Reference: My Medicare number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My Medicare number is 2428778132.",
            "Reference: My Medicare number is <COARSE_NUMBER>.",
        ),
        (
            "Reference: My Medicare number is 2428778132 or similar.",
            "Reference: My Medicare number is <COARSE_NUMBER> or similar.",
        ),
        (
            "Reference: My Medicare number is 2428778132, I think.",
            "Reference: My Medicare number is <COARSE_NUMBER>, I think.",
        ),
        (
            "References: 12345678 and 87654321.",
            "References: <COARSE_NUMBER> and <COARSE_NUMBER>.",
        ),
        (
            "Reference: 1234567.",
            "Reference: 1234567.",
        ),
        (
            "Nothing sensitive here.",
            "Nothing sensitive here.",
        ),
        ("", ""),
        ("   ", "   "),
    ],
)
def test_anonymize_coarse_numbers(
    model_free_analyzer: None,
    text: str,
    expected: str,
) -> None:
    actual = _anonymize.anonymize(
        text,
        entities=["COARSE_NUMBER"],
    )

    assert actual == expected
