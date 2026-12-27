"""Test metar/Station.py."""
from metar import Station


def test_station():
    """Can we build a station object."""
    st = Station.station("KDSM")
    assert st.id == "KDSM"


def test_station_position_string():
    """Station coordinates can be printed without changing their format."""
    location = Station.stations["KEWR"].position
    assert str(location) == f"{location.latitude}, {location.longitude}"


def test_station_position_string_numeric():
    st = Station.station("TEST", latitude=0.0, longitude=-74.5)
    assert str(st.position) == "0.0, -74.5"
