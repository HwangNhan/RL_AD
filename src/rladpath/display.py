"""Presentation only: decimal truncation, never used for model/statistics."""
from decimal import Decimal, ROUND_DOWN, localcontext


def truncate4(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError('Display value must be finite')
    with localcontext() as context:
        context.prec = max(28, len(number.as_tuple().digits) + abs(number.adjusted()) + 8)
        cut = number.quantize(Decimal('0.0001'), rounding=ROUND_DOWN)
    return str(abs(cut) if cut == 0 else cut)
