"""Test precipitation."""
from metar.Datatypes import precipitation


def test_trace():
    """How do we handle trace reports"""
    assert precipitation("0000", "IN").string() == "Trace"
    assert precipitation("0000", "IN").istrace()
    assert not precipitation("0010", "IN").istrace()


def test_unit_conversions():
    """Convert measurable precipitation in either direction."""
    metric = precipitation(2.54, "CM")
    assert metric.value("IN") == 1.0
    assert metric.string("IN") == "1.00in"
    assert precipitation(1.0, "IN").value("CM") == 2.54
