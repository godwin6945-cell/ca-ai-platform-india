"""
Python test helper mirroring the frontend role_masked_text.tsx logic for pytest suite.
"""

def maskValueByRole(
    text: str,
    user_role: str,
    sensitive_type: str = "GENERAL"
):
    normalized_role = (user_role or "").lower().strip()
    privileged_roles = ["partner", "firm_admin"]

    if normalized_role in privileged_roles:
        return {"maskedText": text, "isMasked": False}

    if not text:
        return {"maskedText": text, "isMasked": False}

    masked = text
    if sensitive_type == "PAN":
        if len(text) == 10:
            masked = f"{text[:2]}*****{text[7:]}"
        else:
            masked = "<PAN REDACTED>"
    elif sensitive_type == "GSTIN":
        if len(text) == 15:
            masked = f"{text[:2]}*********{text[11:]}"
        else:
            masked = "<GSTIN REDACTED>"
    elif sensitive_type == "AADHAAR":
        masked = "XXXX-XXXX-" + (text[-4:] if len(text) >= 4 else "XXXX")
    elif sensitive_type == "PHONE":
        masked = "+91 ***** " + (text[-4:] if len(text) >= 4 else "XXXX")
    elif sensitive_type == "BANK":
        masked = "A/C *******" + (text[-4:] if len(text) >= 4 else "XXXX")
    else:
        masked = "****"

    return {"maskedText": masked, "isMasked": True}
