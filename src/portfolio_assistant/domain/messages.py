"""Locale text shared across layers."""


def insufficient_message(locale: str) -> str:
    """Return the localized message for when public evidence is insufficient."""
    return (
        "No tengo información pública suficiente para confirmar ese dato."
        if locale == "es"
        else "I don't have enough public information to confirm that."
    )
