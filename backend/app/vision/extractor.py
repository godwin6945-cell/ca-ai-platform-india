import io
import base64
import logging
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class ExtractedField:
    """Represents a single extracted field with its confidence score."""
    def __init__(self, key: str, value: Any, confidence: float, is_human_corrected: bool = False):
        self.key = key
        self.value = value
        self.confidence = confidence           # 0.0 – 1.0
        self.is_human_corrected = is_human_corrected


class ExtractionResult:
    """Full result from a VisionExtractor run."""
    def __init__(self, fields: List[ExtractedField], raw_text: str, model_version: str):
        self.fields = fields
        self.raw_text = raw_text
        self.model_version = model_version

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_version": self.model_version,
            "raw_text": self.raw_text,
            "fields": [
                {
                    "key": f.key,
                    "value": f.value,
                    "confidence": f.confidence,
                    "is_human_corrected": f.is_human_corrected,
                }
                for f in self.fields
            ],
        }


class VisionExtractor(ABC):
    """
    Pluggable OCR/Vision interface.
    Swap underlying model (PaddleOCR, Llama-3.2-Vision, etc.) by implementing this class.
    ALL implementations MUST route image data through the PII masking layer before
    any external API call.
    """

    @abstractmethod
    def extract(self, image_bytes: bytes, mime_type: str) -> ExtractionResult:
        """Extract structured fields from a bill image."""
        pass


class StubVisionExtractor(VisionExtractor):
    """
    Deterministic stub extractor returning realistic mock data.
    Used until a real vision model is wired in Prompt 7/8.
    """

    MODEL_VERSION = "stub-vision-v0.1"

    def extract(self, image_bytes: bytes, mime_type: str) -> ExtractionResult:
        logger.info(f"[StubVisionExtractor] Processing {len(image_bytes)} bytes ({mime_type})")
        fields = [
            ExtractedField("gstin",          "29AABCU9603R1ZX",            confidence=0.95),
            ExtractedField("vendor_name",    "Reliance Industries Ltd",    confidence=0.91),
            ExtractedField("invoice_number", "INV-2026-00423",             confidence=0.88),
            ExtractedField("invoice_date",   "2026-07-15",                 confidence=0.93),
            ExtractedField("total_amount",   "₹1,18,000.00",               confidence=0.89),
            ExtractedField("taxable_amount", "₹1,00,000.00",               confidence=0.84),
            ExtractedField("cgst",           "₹9,000.00",                  confidence=0.78),   # < typical threshold
            ExtractedField("sgst",           "₹9,000.00",                  confidence=0.76),   # < typical threshold
            ExtractedField("igst",           "₹0.00",                      confidence=0.92),
            ExtractedField("line_items",     [
                {"description": "Industrial Chemicals", "qty": 10, "unit_price": 10000.0, "amount": 100000.0}
            ], confidence=0.72),                                                                # < threshold
        ]
        return ExtractionResult(fields=fields, raw_text="[stub raw OCR text]", model_version=self.MODEL_VERSION)
