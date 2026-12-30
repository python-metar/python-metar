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


def test_millimeters():
    assert precipitation(25.4, "MM").string("IN") == "1.00in"
    assert precipitation(25.4, "MM").string("CM") == "2.54cm"
    assert precipitation(1, "IN").string("MM") == "25.40mm"
    assert precipitation(1, "CM").string("MM") == "10.00mm"
