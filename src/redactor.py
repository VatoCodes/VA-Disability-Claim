"""
RedactionWrapper — Modular PII redaction engine.

Default backend: Microsoft Presidio (local, rule + NLP-based).
Upgrade path:   John Snow Labs (JSL) Healthcare NLP (containerised).

The wrapper auto-registers custom military recognizers from recognizers.py.
"""

from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine

from src.recognizers import ALL_MILITARY_RECOGNIZERS


class RedactionWrapper:
    """Swap-ready PII redaction interface."""

    SUPPORTED_ENGINES = ("presidio", "jsl")

    def __init__(self, engine: str = "presidio"):
        """
        Args:
            engine: "presidio" (default) or "jsl" (stub — requires container).
        """
        if engine not in self.SUPPORTED_ENGINES:
            raise ValueError(
                f"Unsupported engine '{engine}'. Choose from {self.SUPPORTED_ENGINES}."
            )
        self.engine = engine

        if engine == "presidio":
            self._init_presidio()

    # ------------------------------------------------------------------
    # Presidio initialisation
    # ------------------------------------------------------------------
    def _init_presidio(self) -> None:
        self.analyzer = AnalyzerEngine()
        self.anonymizer = AnonymizerEngine()

        # Register custom military recognizers
        for recognizer in ALL_MILITARY_RECOGNIZERS:
            self.analyzer.registry.add_recognizer(recognizer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def redact(self, text: str, language: str = "en") -> str:
        """
        Redact PII from the supplied text.

        Returns:
            The anonymised text with PII replaced by entity placeholders.
        """
        if self.engine == "presidio":
            return self._presidio_redact(text, language)
        elif self.engine == "jsl":
            return self._jsl_redact(text, language)
        else:
            raise RuntimeError(f"Engine '{self.engine}' not initialised.")

    # ------------------------------------------------------------------
    # Backend: Presidio
    # ------------------------------------------------------------------
    def _presidio_redact(self, text: str, language: str) -> str:
        analysis_results = self.analyzer.analyze(text=text, language=language)
        anonymised = self.anonymizer.anonymize(
            text=text, analyzer_results=analysis_results
        )
        return anonymised.text

    # ------------------------------------------------------------------
    # Backend: JSL (stub — swap in when container is available)
    # ------------------------------------------------------------------
    def _jsl_redact(self, text: str, language: str) -> str:
        """
        Placeholder for John Snow Labs Healthcare NLP redaction.

        To activate:
        1. Pull the JSL Medical-Visual-LLM container.
        2. Implement the API call to the local JSL endpoint here.
        3. Return the redacted text.

        For now, this raises an error to prevent silent fallback.
        """
        raise NotImplementedError(
            "JSL Healthcare NLP engine is not yet configured. "
            "Pull the JSL container and implement _jsl_redact() to enable."
        )
