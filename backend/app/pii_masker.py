"""
PII Masking Layer — NFR-Security-3 & DPDP Act 2023 Implementation.

Defense-in-depth: two-stage pipeline:
  Stage 1 — Regex: deterministic, fast, covers well-formatted PII
  Stage 2 — NER  : spaCy en_core_web_sm for PERSON/ORG in messy OCR text

Masking runs before ANY data leaves the tenant boundary to an external LLM API.
Even for self-hosted LLMs within the same VPC this layer must NOT be skipped.

Call sites already wired in:
  - bill_pipeline.py   → mask_image_bytes() + mask_fields()
  - rag/engine.py      → mask_text()
  - notice_service.py  → mask_text() (via pii_masker import)
  - gst/reconciler.py  → mask_text() (vendor name / GSTIN in prompts)
"""
import logging
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Regex patterns for Indian financial PII ────────────────────────────────────
# Each entry: (label, compiled_pattern)
_PII_PATTERNS: List[Tuple[str, re.Pattern]] = [
    # GSTIN: 15-char format  e.g. 22AAAAA0000A1Z5
    ("GSTIN",        re.compile(
        r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[0-9A-Z]{1}Z[0-9A-Z]{1}\b"
    )),
    # PAN: 10-char  e.g. ABCDE1234F
    ("PAN",          re.compile(
        r"\b[A-Z]{5}[0-9]{4}[A-Z]{1}\b"
    )),
    # Aadhaar: 12 digits, optional spaces/hyphens  e.g. 2345 6789 0123
    ("AADHAAR",      re.compile(
        r"\b[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4}\b"
    )),
    # IFSC Code  e.g. SBIN0001234
    ("IFSC",         re.compile(
        r"\b[A-Z]{4}0[A-Z0-9]{6}\b"
    )),
    # Indian mobile  e.g. 9876543210 / +91 98765 43210
    ("PHONE",        re.compile(
        r"(?:\+91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}\b"
    )),
    # Bank account: 8–18 consecutive digits in a financial-context line
    # (must be preceded/followed by whitespace or punctuation to avoid matching amounts)
    ("BANK_ACCOUNT", re.compile(
        r"(?<!\d)\d{8,18}(?!\d)"
    )),
    # Email
    ("EMAIL",        re.compile(
        r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
    )),
]


def _try_load_spacy():
    """Load spaCy NER model, returning None if not available (test/offline env)."""
    try:
        import spacy
        return spacy.load("en_core_web_sm")
    except Exception:
        logger.warning(
            "[PIIMaskingLayer] spaCy en_core_web_sm not available — "
            "NER fallback disabled; regex-only masking active."
        )
        return None


class PIIMaskingLayer:
    """
    Central PII masking layer — NFR-Security-3 and DPDP Act 2023.

    COMPLIANCE REQUIREMENTS:
      • All LLM / Vision call paths MUST route through this layer.
      • Masking applies even for self-hosted LLMs (defense-in-depth).
      • Tokens are non-reversible by default. Use mask_text_reversible()
        when the internal draft preview needs to restore values.
      • mask_image_bytes() performs best-effort pixel redaction when
        pytesseract is available; otherwise logs a warning and returns
        bytes unchanged (text masking at the prompt level is the true gate).
    """

    def __init__(self):
        self._nlp = None          # lazy-load on first use
        self._nlp_attempted = False

    def _nlp_model(self):
        if not self._nlp_attempted:
            self._nlp = _try_load_spacy()
            self._nlp_attempted = True
        return self._nlp

    # ──────────────────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────────────────

    def mask_text(self, text: str) -> str:
        """
        NFR-Security-3: Mask PII in free-form text before any external LLM call.
        Stage 1: regex (deterministic, well-formatted PII).
        Stage 2: spaCy NER (PERSON / ORG / GPE in messy OCR output).
        Returns text with all detected PII replaced by labeled tokens.
        """
        if not text:
            return text
        masked, _ = self._mask_with_mapping(text)
        return masked

    def mask_text_reversible(self, text: str) -> Tuple[str, Dict[str, str]]:
        """
        Returns (masked_text, token_to_original_map).
        Use ONLY for internal draft preview — not for external LLM calls.
        """
        return self._mask_with_mapping(text)

    def mask_fields(self, fields: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Mask PII values inside a list of field dicts (from VisionExtractor output).
        Each dict: {"key": str, "value": str, "confidence": float}
        Returns a new list with values masked; keys and confidence unchanged.
        """
        masked_fields = []
        for f in fields:
            masked_f = dict(f)
            if isinstance(masked_f.get("value"), str):
                masked_f["value"] = self.mask_text(masked_f["value"])
            masked_fields.append(masked_f)
        return masked_fields

    def unmask_fields(
        self,
        masked_fields: List[Dict[str, Any]],
        mapping: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        """
        Reverses masking using the token→original mapping from mask_text_reversible().
        Use ONLY for internal draft preview display; never send unmasked data to LLM.
        """
        if not mapping:
            return masked_fields
        unmasked = []
        for f in masked_fields:
            uf = dict(f)
            if isinstance(uf.get("value"), str):
                val = uf["value"]
                for token, original in mapping.items():
                    val = val.replace(token, original)
                uf["value"] = val
            unmasked.append(uf)
        return unmasked

    def mask_image_bytes(self, image_bytes: bytes) -> bytes:
        """
        Best-effort image-level PII redaction.
        When pytesseract + PIL are available: OCR → locate PII bounding boxes → black out.
        Fallback: returns image_bytes unchanged with a logged warning.
        Text masking at the prompt/LLM-input level is the authoritative security gate.
        """
        try:
            from PIL import Image, ImageDraw
            import pytesseract
            import io

            img = Image.open(io.BytesIO(image_bytes))
            data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
            draw = ImageDraw.Draw(img)

            words = data.get("text", [])
            lefts  = data.get("left", [])
            tops   = data.get("top", [])
            widths = data.get("width", [])
            heights = data.get("height", [])

            for i, word in enumerate(words):
                if not word.strip():
                    continue
                # Check if word is part of a PII pattern
                for _label, pattern in _PII_PATTERNS:
                    if pattern.search(word):
                        x, y, w, h = lefts[i], tops[i], widths[i], heights[i]
                        draw.rectangle([x, y, x + w, y + h], fill="black")
                        break

            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()

        except ImportError:
            logger.warning(
                "[PIIMaskingLayer] pytesseract/PIL not available — "
                "image-level pixel redaction skipped. "
                "Text masking at LLM prompt level remains active."
            )
            return image_bytes
        except Exception as e:
            logger.warning(f"[PIIMaskingLayer] Image redaction failed: {e} — returning original bytes.")
            return image_bytes

    # ──────────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _mask_with_mapping(self, text: str) -> Tuple[str, Dict[str, str]]:
        """Apply regex then NER, return (masked_text, {token: original})."""
        mapping: Dict[str, str] = {}
        counters: Dict[str, int] = {}

        # ── Stage 1: Regex ────────────────────────────────────────────────────
        for label, pattern in _PII_PATTERNS:
            def replacer(m: re.Match, _label=label) -> str:
                original = m.group(0)
                # Reuse token if same value appears twice
                for tok, orig in mapping.items():
                    if orig == original:
                        return tok
                counters[_label] = counters.get(_label, 0) + 1
                token = f"<{_label}_REDACTED_{counters[_label]}>"
                mapping[token] = original
                return token
            text = pattern.sub(replacer, text)

        # ── Stage 2: spaCy NER (PERSON / ORG / GPE) ──────────────────────────
        nlp = self._nlp_model()
        if nlp:
            try:
                doc = nlp(text)
                # Process entities in reverse order to preserve string offsets
                ents = sorted(doc.ents, key=lambda e: e.start_char, reverse=True)
                for ent in ents:
                    if ent.label_ in ("PERSON", "ORG", "GPE"):
                        original = ent.text
                        # Skip if already replaced by a token
                        if original.startswith("<") and original.endswith(">"):
                            continue
                        label = f"NER_{ent.label_}"
                        counters[label] = counters.get(label, 0) + 1
                        token = f"<{label}_REDACTED_{counters[label]}>"
                        mapping[token] = original
                        text = text[:ent.start_char] + token + text[ent.end_char:]
            except Exception as e:
                logger.warning(f"[PIIMaskingLayer] NER stage failed: {e} — regex masking still applied.")

        return text, mapping


# Module-level singleton — all callers import this instance
pii_masker = PIIMaskingLayer()
