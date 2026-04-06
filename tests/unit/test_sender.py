"""Unit tests for sender detection and normalization."""

from __future__ import annotations

from fb_messenger.processing.sender import (
    SENDER_HYOSEOP,
    SENDER_MANUL,
    SENDER_UNKNOWN,
    SenderDetector,
)


class TestSenderDetector:
    def test_normalize_manul_korean(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("보미") == SENDER_MANUL
        assert sender_detector.normalize_sender("박보미") == SENDER_MANUL
        assert sender_detector.normalize_sender("마눌") == SENDER_MANUL

    def test_normalize_manul_english(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("Bomi Park") == SENDER_MANUL

    def test_normalize_hyoseop_korean(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("효섭") == SENDER_HYOSEOP

    def test_normalize_hyoseop_english(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("Hyo-Seop Kim") == SENDER_HYOSEOP
        assert sender_detector.normalize_sender("hyoseop") == SENDER_HYOSEOP

    def test_unknown_sender_returns_original(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("SomeRandomPerson") == "SomeRandomPerson"

    def test_empty_sender(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("") == SENDER_UNKNOWN

    def test_compound_name_manul(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("박보미 (Bomi)") == SENDER_MANUL

    def test_compound_name_hyoseop(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.normalize_sender("Hyo-Seop Kim") == SENDER_HYOSEOP

    def test_sender_name_for_label(self, sender_detector: SenderDetector) -> None:
        assert sender_detector.sender_name_for_label(SENDER_MANUL) == "박보미"
        assert sender_detector.sender_name_for_label(SENDER_HYOSEOP) == "Hyo-Seop Kim"
        assert sender_detector.sender_name_for_label("other") == "other"

    def test_custom_variants(self) -> None:
        detector = SenderDetector(
            manul_variants=("Alice",),
            hyoseop_variants=("Bob",),
        )
        assert detector.normalize_sender("Alice Smith") == SENDER_MANUL
        assert detector.normalize_sender("Bob Jones") == SENDER_HYOSEOP
