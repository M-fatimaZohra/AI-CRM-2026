import re


def format_for_channel(channel: str, text: str, customer_name: str = "") -> str:
    if channel == "whatsapp":
        return _format_whatsapp(text)
    if channel == "email":
        return _format_email(text, customer_name)
    return _format_web_form(text)


def _format_whatsapp(text: str) -> str:
    # Strip markdown
    text = re.sub(r"\*+([^*]+)\*+", r"\1", text)
    text = re.sub(r"#+\s", "", text)
    text = re.sub(r"\n{2,}", " ", text)
    text = text.strip()

    # Hard truncate at 300 chars on word boundary
    if len(text) > 300:
        truncated = text[:297].rsplit(" ", 1)[0]
        text = truncated + "..."
    return text


def _format_email(text: str, customer_name: str = "") -> str:
    first_name = customer_name.split()[0] if customer_name else "there"
    has_greeting = any(
        text.lower().startswith(p)
        for p in ("dear ", "hi ", "hello ", "good ")
    )
    has_signature = any(
        p in text.lower()
        for p in ("best regards", "kind regards", "sincerely", "the pingnest team")
    )

    if not has_greeting:
        text = f"Hi {first_name},\n\n{text}"
    if not has_signature:
        text = f"{text}\n\nBest regards,\nThe PingNest Team"
    return text


def _format_web_form(text: str) -> str:
    # Strip heavy markdown headers, keep bold/italic
    text = re.sub(r"#+\s", "", text)
    return text.strip()
