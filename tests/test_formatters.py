"""Unit tests for presentation layer truncation formatter."""
import pytest
from decimal import Decimal
from rladpath.utils.formatters import truncate_4dp


def test_truncate_4dp_canonical_examples():
    assert truncate_4dp(93) == "93.0000"
    assert truncate_4dp(85.0333999) == "85.0333"
    assert truncate_4dp(-1.2345999) == "-1.2345"
    assert truncate_4dp(0.0) == "0.0000"
    assert truncate_4dp(-0.0) == "0.0000"
    assert truncate_4dp(-0.00001) == "0.0000"
    assert truncate_4dp(12.3) == "12.3000"
    assert truncate_4dp(Decimal("100.99999")) == "100.9999"


def test_truncate_4dp_edge_cases():
    assert truncate_4dp(None) == "N/A"
    assert truncate_4dp("NaN") == "N/A"
    assert truncate_4dp("nan") == "N/A"
    assert truncate_4dp(float("inf")) == "inf"
    assert truncate_4dp(float("-inf")) == "-inf"
    assert truncate_4dp("-0.00009") == "0.0000"
