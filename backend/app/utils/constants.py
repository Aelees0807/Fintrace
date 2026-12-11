from decimal import Decimal

TRANSACTION_TYPES = ("income", "expense")
CATEGORY_TYPES = ("income", "expense", "both")
TRANSACTION_CHANNELS = ("online", "offline")

# Mandatory Payment Method -> Transaction Channel mapping.
# None indicates manual selection ('online' or 'offline') is allowed.
PAYMENT_METHOD_CHANNEL_MAP: dict[str, str | None] = {
    "upi": "online",
    "net_banking": "online",
    "debit_card": "online",
    "credit_card": "online",
    "bank_transfer": "online",
    "cash": "offline",
    "other": None,
}

PAYMENT_METHODS = tuple(PAYMENT_METHOD_CHANNEL_MAP.keys())

MAX_FINANCIAL_AMOUNT = Decimal("999999999999.99")


def resolve_and_validate_channel(
    payment_method: str,
    transaction_channel: str | None,
) -> tuple[bool, str | None, str | None]:
    """
    Validate payment_method and transaction_channel consistency.
    Returns (is_valid, resolved_channel, error_message).
    """
    if payment_method not in PAYMENT_METHOD_CHANNEL_MAP:
        return False, None, "Unsupported payment method."

    expected = PAYMENT_METHOD_CHANNEL_MAP[payment_method]

    if expected is None:
        if transaction_channel not in TRANSACTION_CHANNELS:
            return False, None, "Transaction channel must be 'online' or 'offline' for payment method 'other'."
        return True, transaction_channel, None

    # Predefined digital/cash methods
    if transaction_channel is None:
        return True, expected, None

    if transaction_channel != expected:
        return (
            False,
            None,
            f"Payment method '{payment_method}' requires transaction_channel='{expected}'.",
        )

    return True, expected, None
