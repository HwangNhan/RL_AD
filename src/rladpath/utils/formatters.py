"""Presentation-layer numeric formatters adhering strictly to truncation-toward-zero at 4 decimal places.

Mandated by Audit A1(10) Section 14:
- Computations keep full precision.
- Truncate toward zero to 4 decimal places strictly at presentation layer (UI, reports, display strings).
- Do not use binary round() or f-string rounding.
- Canonical examples:
    93          -> "93.0000"
    85.0333999  -> "85.0333"
    -1.2345999  -> "-1.2345"
    -0.00001    -> "0.0000"
"""
import math
from decimal import Decimal, ROUND_DOWN
from typing import Union, Optional


def truncate_4dp(value: Optional[Union[int, float, str, Decimal]]) -> str:
    """Formats a number to exactly 4 decimal places, truncating towards zero."""
    if value is None:
        return "N/A"
    
    if isinstance(value, str):
        v_str = value.strip()
        if v_str.lower() in ("nan", "none", "n/a"):
            return "N/A"
        if v_str.lower() in ("inf", "+inf"):
            return "Infinity"
        if v_str.lower() == "-inf":
            return "-Infinity"
        try:
            d = Decimal(v_str)
        except Exception:
            return v_str
    elif isinstance(value, Decimal):
        d = value
    else:
        if not math.isfinite(value):
            return str(value)
        d = Decimal(str(value))

    # Quantize using ROUND_DOWN (truncation towards zero)
    truncated = d.quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
    
    # Avoid negative zero "-0.0000"
    if truncated == Decimal("-0.0000") or truncated == Decimal("0.0000"):
        return "0.0000"
        
    return f"{truncated:.4f}"
