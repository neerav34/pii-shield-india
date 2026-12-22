"""Adapters: every system becomes text -> [(type, start, end)]."""

from collections.abc import Callable
from importlib import metadata
from typing import Any

from bench import baseline_regex
from pii_shield import Shield

Span = tuple[str, int, int]
Predictor = Callable[[str], list[Span]]

PRESIDIO_MAP = {"IN_PAN": "PAN", "IN_AADHAAR": "AADHAAR", "EMAIL_ADDRESS": "EMAIL"}
SHARED_TYPES = {"PAN", "AADHAAR", "EMAIL"}  # entities both systems support
ALL_TYPES = {"PAN", "AADHAAR", "EMAIL", "PHONE", "UPI", "IFSC"}
SPACY_MODEL = "en_core_web_sm"


def shield_predictor() -> Predictor:
    s = Shield()
    return lambda text: [(f.type, f.start, f.end) for f in s.redact(text).findings]


def baseline_predictor() -> Predictor:
    return baseline_regex.find


def presidio_raw() -> tuple[
    Callable[[str], list[tuple[str, int, int, float]]] | None, dict[str, Any]
]:
    """Presidio restricted to the entities it ships that we also support. None if unavailable."""
    try:
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_analyzer.predefined_recognizers import InAadhaarRecognizer, InPanRecognizer

        conf = {
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": SPACY_MODEL}],
        }
        registry = RecognizerRegistry()
        registry.load_predefined_recognizers(["en"])
        registry.add_recognizer(InPanRecognizer())  # not enabled in the default registry
        registry.add_recognizer(InAadhaarRecognizer())
        engine = AnalyzerEngine(
            registry=registry,
            nlp_engine=NlpEngineProvider(nlp_configuration=conf).create_engine(),
            supported_languages=["en"],
        )
    except Exception as e:  # missing package or spaCy model
        return None, {"error": f"{type(e).__name__}: {e}"}
    info = {
        "presidio-analyzer": metadata.version("presidio-analyzer"),
        "spacy": metadata.version("spacy"),
        SPACY_MODEL: metadata.version(SPACY_MODEL),
        "entities": sorted(PRESIDIO_MAP),
        "language": "en",
    }

    def run(text: str) -> list[tuple[str, int, int, float]]:
        res = engine.analyze(
            text=text, language="en", entities=list(PRESIDIO_MAP), score_threshold=0.0
        )
        return [(PRESIDIO_MAP[r.entity_type], r.start, r.end, r.score) for r in res]

    return run, info
