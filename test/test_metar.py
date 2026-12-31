"""Test the main Metar Library."""
import warnings
from datetime import datetime, timedelta, timezone

import pytest
import metar
from metar import Metar

# METAR fragments used in tests, below
sta_time = "KEWR 101651Z "
sta_time_mod = "KEWR 101651Z AUTO "
sta_time_wind = "KEWR 101651Z 00000KT "

today = datetime.now(timezone.utc)
tomorrow = today + timedelta(days=1)


def raisesParserError(code):
    """Helper to test the a given code raises a Metar.ParserError."""
    with pytest.raises(Metar.ParserError):
        Metar.Metar(code)


def test_xlate_loc():
    """Test that xlate_loc does the right thing."""
    Metar.debug = True
    report = Metar.Metar(
        "METAR KEWR 111851Z VRB03G19KT 2SM R04R/3000VP6000FT TSRA BR FEW015 "
        "BKN040CB BKN065 OVC200 22/22 A2987 RMK AO2 PK WND 29028/1817 WSHFT "
        "1812 TSB05RAB22 SLP114 FRQ LTGICCCCG TS OHD AND NW-N-E MOV NE "
        "P0013 T02270215"
    )
    mstring = str(report)
    assert mstring.find("thunderstorm overhead") > -1


def test_module():
    """Test that module level things are defined."""
    assert hasattr(metar, "__version__")


def test_issue114_multiplebecominggroups():
    """multiple BECMG (becoming) groups should be possible"""
    code = (
        "METAR WSSS 280900Z 26009KT 180V350 0600 R20R/1900D R20C/1600D +TSRA FEW008 SCT013CB FEW015TCU 24/23 Q1010 "
        "BECMG FM0920 TL0930 3000 TSRA "
        "BECMG FM1000 TL1020 6000 NSW"
    )

    metar = Metar.Metar(code)
    assert metar.decode_completed
    assert len(metar._trend_groups) == 10
    assert metar.trend() == "BECMG FM0920 TL0930 3000 TSRA BECMG FM1000 TL1020 6000 NSW"


@pytest.mark.parametrize("trailstr", ["", "=", "=  "])
def test_issue84_trimequals(trailstr):
    """A trailing = in METAR should not trip up the ingest."""
    code = (
        "KABI 031752Z 30010KT 6SM BR FEW009 OVC036 02/01 A3003 RMK AO2 "
        "SLP176 60001 I%i003 T00170006 10017 21006 56017"
    )
    assert Metar.Metar("%s%s" % (code, trailstr)).decode_completed


@pytest.mark.parametrize("hours", [1, 3, 6])
def test_issue77_ice_accretion(hours):
    """Metar parser supports ice accretion data."""
    report = Metar.Metar(
        (
            "KABI 031752Z 30010KT 6SM BR FEW009 OVC036 02/01 A3003 RMK AO2 "
            "SLP176 60001 I%i003 T00170006 10017 21006 56017"
        )
        % (hours,)
    )
    myattr = "ice_accretion_%ihr" % (hours,)
    assert abs(getattr(report, myattr).value("IN") - 0.03) < 0.001
    assert str(report).find("Ice Accretion") > 0


def test_issue64_cloudkeyerror():
    """Lookup on CLOUD_TYPE should not keyerror."""
    report = Metar.Metar(
        "METAR LOXZ 141420Z 08006KT 20KM VCSH FEW025SC SCT040SC BKN090AC "
        "21/14 Q1015 BECMG SCT090"
    )
    res = report.sky_conditions()
    ans = (
        "a few stratocumulus at 2500 feet; scattered stratocumulus at "
        "4000 feet; broken altocumulus at 9000 feet"
    )
    assert res == ans
    mstring = report.string()
    assert mstring.find("altocumulus") > -1


def test_issue67_precip_text():
    """Check that a missing cloud group is not reported as weather."""
    report = Metar.Metar(
        "METAR FSIA 220100Z AUTO 14014KT 120V180 9999 ///////// " "27/23 Q1010"
    )
    res = report.present_weather()
    assert res == ""


def test_issue40_runwayunits():
    """Check reported units on runway visual range."""
    report = Metar.Metar(
        "METAR KPIT 091955Z COR 22015G25KT 3/4SM R28L/2600FT TSRA OVC010CB "
        "18/16 A2992 RMK SLP045 T01820159"
    )
    res = report.runway_visual_range()
    assert res == "on runway 28L, 2600 feet"
    res = report.runway_visual_range("M")
    assert res == "on runway 28L, 792 meters"

def test_issue107_runwayunits():
    """Check reported units on runway visual range defaulting to meters."""
    report = Metar.Metar(
        "METAR KPIT 091955Z COR 22015G25KT 3/4SM R28L/1500 TSRA OVC010CB "
        "18/16 A2992 RMK SLP045 T01820159"
    )
    res = report.runway_visual_range()
    assert res == "on runway 28L, 1500 meters"
    res = report.runway_visual_range("FT")
    assert res == "on runway 28L, 4921 feet"


@pytest.mark.parametrize(
    "rvr, units, expected",
    [
        ("R28L/M0600VP6000FT", None, "from less than 600 to greater than 6000 feet"),
        ("R28L/1500V1800U", "KM", "from 1.5 to 1.8 km, increasing"),
        ("R28L/1500V1800", None, "from 1500 to 1800 meters"),
    ],
)
def test_variable_runway_visual_range(rvr, units, expected):
    """Format both limits consistently and show the unit once."""
    report = Metar.Metar("METAR KPIT 091955Z 22015KT 1200 " + rvr)
    assert report.runway_visual_range(units) == "on runway 28L, " + expected


@pytest.mark.parametrize(
    "suffix, text",
    [("U", "increasing"), ("D", "decreasing"), ("N", "no distinct tendency")],
)
@pytest.mark.parametrize("rvr", ["R28L/1500", "R28L/1500V1800", "R28L/2600FT"])
def test_issue196_runway_tendency(suffix, text, rvr):
    """Retain reported RVR tendencies without changing the range record shape."""
    report = Metar.Metar("METAR KPIT 091955Z 22015KT 1200 " + rvr + suffix)
    assert report.runway_tendencies == [suffix]
    assert len(report.runway[0]) == 4
    assert report.runway_visual_range().endswith(", " + text)
    assert report.runway_visual_range("M").endswith(", " + text)


def test_issue196_multiple_runway_tendencies():
    """Keep each runway's reported tendency distinct from absent information."""
    report = Metar.Metar(
        "SPECI EFHK 171037Z 18011KT 1200 "
        "R04L/1700N R15/1800 R22L/1800U R22R/1600D -SG BR OVC002 M03/M03 Q1031"
    )
    assert report.runway_tendencies == ["N", None, "U", "D"]
    assert report.runway_visual_range() == (
        "on runway 04L, 1700 meters, no distinct tendency; "
        "on runway 15, 1800 meters; on runway 22L, 1800 meters, increasing; "
        "on runway 22R, 1600 meters, decreasing"
    )


@pytest.mark.parametrize("suffix", ["", "/", "//", "UD"])
def test_runway_tendency_not_reported(suffix):
    """Do not infer a tendency from missing or ambiguous legacy suffixes."""
    report = Metar.Metar("METAR KPIT 091955Z 22015KT 1200 R28L/1500" + suffix)
    assert report.runway_tendencies == [None]
    assert report.runway_visual_range() == "on runway 28L, 1500 meters"


def test_runway_tendency_alignment():
    """Ignored missing ranges and repeated runway names must not mix tendencies."""
    report = Metar.Metar(
        "METAR KPIT 091955Z 22015KT 1200 RVRNO R28L/////N "
        "R28L/1500U R28L/1600D R28L/1700"
    )
    assert report.runway_tendencies == ["U", "D", None]
    assert report.runway_visual_range() == (
        "on runway 28L, 1500 meters, increasing; "
        "on runway 28L, 1600 meters, decreasing; on runway 28L, 1700 meters"
    )

@pytest.mark.parametrize("RVR", ["R28L/////", "R28L/////FT", "R28L//////", "R28L/////N"])
def test_issue26_runway_slashes(RVR):
    """Check RVR with slashes decoding."""
    report = Metar.Metar(
        "METAR KPIT 091955Z COR 22015G25KT 3/4SM R28L/2600FT {} TSRA OVC010CB "
        "18/16 A2992 RMK SLP045 T1820160".format(RVR)
    )
    assert len(report.runway) == 1

def test_010_parseType_default():
    """Check default value of the report type."""
    assert Metar.Metar("KEWR").type == "METAR"


def test_011_parseType_legal():
    """Check parsing of the report type."""
    assert Metar.Metar("METAR").type, "METAR"
    assert Metar.Metar("SPECI").type, "SPECI"
    assert Metar.Metar("METAR").correction is None
    assert Metar.Metar("METAR COR").correction == "COR"
    raisesParserError("TAF")


def test_020_parseStation_legal():
    """Check parsing of the station code."""
    assert Metar.Metar("KEWR").station_id == "KEWR"
    assert Metar.Metar("METAR KEWR").station_id == "KEWR"
    assert Metar.Metar("METAR COR KEWR").station_id == "KEWR"
    assert Metar.Metar("BIX1").station_id == "BIX1"
    assert Metar.Metar("K256").station_id == "K256"


def test_021_parseStation_illegal():
    """Check rejection of illegal station codes."""
    raisesParserError("1ABC")
    raisesParserError("METAR METAR")
    raisesParserError("METAR DC")
    raisesParserError("METAR A")
    raisesParserError("kewr")


def test_030_parseTime_legal():
    """Check parsing of the time stamp."""
    report = Metar.Metar("KEWR 101651Z")
    assert report.decode_completed
    assert report.time.day == 10
    assert report.time.hour == 16
    assert report.time.minute == 51
    if today.day > 10 or (today.hour > 16 and today.day == 10):
        assert report.time.month == today.month
    if today.month > 1 or today.day > 10:
        assert report.time.year == today.year


@pytest.mark.parametrize(
    "hour, minute, cycle",
    [(23, 44, 23), (23, 45, 0), (0, 0, 0), (0, 44, 0), (0, 45, 1)],
)
def test_midnight_cycle(hour, minute, cycle):
    """The observation cycle wraps to zero without changing the timestamp."""
    report = Metar.Metar(f"KEWR 31{hour:02d}{minute:02d}Z", month=12, year=2020)
    assert report.time == datetime(2020, 12, 31, hour, minute)
    assert report.cycle == cycle
    assert f"cycle {cycle}" in report.report_type()


def test_031_parseTime_specify_year():
    """Check that the year can be specified."""
    other_year = 2003

    report = Metar.Metar("KEWR 101651Z", year=other_year)
    assert report.decode_completed
    assert report.time.year == other_year


def test_032_parseTime_specify_month():
    """Check that the month can be specified."""
    last_month = ((today.month - 2) % 12) + 1

    report = Metar.Metar("KEWR 101651Z", month=last_month)
    assert report.decode_completed
    assert report.time.month == last_month


def test_033_parseTime_auto_month():
    """Test assignment of time to previous month."""
    # To test this, we need a date last month that is with a greater day
    # than today, which does not always exist!
    last_month = today.replace(day=1) - timedelta(days=1)
    if last_month.day <= today.day:
        return

    report = Metar.Metar(f"KEWR {last_month.day:02.0f}1651Z")
    assert report.decode_completed
    assert report.time.day == last_month.day
    assert report.time.month == last_month.month
    assert report.time.year == last_month.year


def test_034_parseTime_auto_year():
    """Check that year is adjusted if specified month is in the future."""
    next_month = (today.month % 12) + 1
    last_year = today.year - 1

    report = Metar.Metar("KEWR 101651Z", month=next_month)
    assert report.decode_completed
    assert report.time.month == next_month
    if next_month > 1:
        assert report.time.year == last_year
    else:
        assert report.time.year == today.year


def test_035_parseTime_suppress_auto_month():
    """Check that explicit month suppresses automatic month rollback."""
    next_day = tomorrow.day
    if next_day > today.day:
        last_year = today.year - 1

        timestr = "%02d1651Z" % (next_day)
        report = Metar.Metar("KEWR " + timestr, month=1)
        assert report.decode_completed
        assert report.time.day == next_day
        assert report.time.month == 1
        if today.month > 1:
            assert report.time.year == today.year
        else:
            assert report.time.year == last_year


def test_040_parseModifier_default():
    """Check default 'modifier' value."""
    assert Metar.Metar("KEWR").mod == "AUTO"


def test_041_parseModifier():
    """Check parsing of 'modifier' groups."""
    assert Metar.Metar(sta_time + "AUTO").mod == "AUTO"
    assert Metar.Metar(sta_time + "COR").mod == "COR"


def test_042_parseModifier_nonstd():
    """Check parsing of nonstandard 'modifier' groups."""

    def report(mod_group):
        """(Macro) Return Metar object from parsing the modifier group."""
        return Metar.Metar(sta_time + mod_group)

    assert report("RTD").mod == "RTD"
    assert report("TEST").mod == "TEST"
    assert report("CCA").mod == "CCA"
    assert report("CCB").mod == "CCB"
    assert report("CCC").mod == "CCC"
    assert report("CCD").mod == "CCD"
    assert report("CCE").mod == "CCE"
    assert report("CCF").mod == "CCF"
    assert report("CCG").mod == "CCG"
    assert report("CORR").mod == "COR"
    assert report("FINO").mod == "NO DATA"
    assert report("NIL").mod == "NO DATA"


def test_043_parseModifier_illegal():
    """Check rejection of illegal 'modifier' groups."""
    raisesParserError(sta_time + "auto")
    raisesParserError(sta_time + "CCH")
    raisesParserError(sta_time + "MAN")


def test_140_parseWind():
    """Check parsing of wind groups."""
    report = Metar.Metar(sta_time + "09010KT")
    assert report.decode_completed
    assert report.wind_dir.value() == 90
    assert report.wind_speed.value() == 10
    assert report.wind_gust is None
    assert report.wind_dir_from is None
    assert report.wind_dir_from is None
    assert report.wind() == "E at 10 knots"

    report = Metar.Metar(sta_time + "09010MPS")
    assert report.decode_completed
    assert report.wind_speed.value() == 10
    assert report.wind_speed.value("KMH") == 36
    assert report.wind() == "E at 19 knots"
    assert report.wind("MPS") == "E at 10 mps"
    assert report.wind("KMH") == "E at 36 km/h"

    report = Metar.Metar(sta_time + "09010KMH")
    assert report.decode_completed
    assert report.wind_speed.value() == 10
    assert report.wind() == "E at 5 knots"
    assert report.wind("KMH") == "E at 10 km/h"

    report = Metar.Metar(sta_time + "090010KT")
    assert report.decode_completed
    assert report.wind_dir.value() == 90
    assert report.wind_speed.value() == 10

    report = Metar.Metar(sta_time + "000000KT")
    assert report.decode_completed
    assert report.wind_dir.value() == 0
    assert report.wind_speed.value() == 0
    assert report.wind() == "calm"

    report = Metar.Metar(sta_time + "VRB03KT")
    assert report.decode_completed
    assert report.wind_dir is None
    assert report.wind_speed.value() == 3
    assert report.wind() == "variable at 3 knots"

    report = Metar.Metar(sta_time + "VRB00KT")
    assert report.decode_completed
    assert report.wind() == "calm"

    report = Metar.Metar(sta_time + "VRB03G40KT")
    assert report.decode_completed
    assert report.wind_dir is None
    assert report.wind_speed.value() == 3
    assert report.wind_gust.value() == 40
    assert report.wind_dir_from is None
    assert report.wind_dir_to is None
    assert report.wind() == "variable at 3 knots, gusting to 40 knots"

    report = Metar.Metar(sta_time + "21010G30KT")
    assert report.decode_completed
    assert report.wind() == "SSW at 10 knots, gusting to 30 knots"

    report = Metar.Metar(sta_time + "21010KT 180V240")
    assert report.wind_dir.value() == 210
    assert report.wind_speed.value() == 10
    assert report.wind_gust is None
    assert report.wind_dir_from.value() == 180
    assert report.wind_dir_to.value() == 240
    assert report.wind() == "S to WSW at 10 knots"


def test_141_parseWind_nonstd():
    """Check parsing of nonstandard wind groups."""

    def report(wind_group):
        """(Macro) Return Metar object from parsing the given wind group."""
        return Metar.Metar(sta_time + wind_group)

    assert report("OOOOOKT").wind_speed.value() == 0
    assert report("OOOOOKT").wind() == "calm"

    assert report("09010K").wind_speed.string() == "10 knots"
    assert report("09010T").wind_speed.string() == "10 knots"
    assert report("09010LT").wind_speed.string() == "10 knots"
    assert report("09010KTS").wind_speed.string() == "10 knots"
    # Default wind speed units are knots since US station_id is used
    assert report("09010").wind_speed.string() == "10 knots"

    assert report("VRBOOK").wind_speed.value() == 0
    assert report("VRBOOK").wind() == "calm"

    assert report("///00KT").wind() == "calm"
    assert report("///05KT").wind() == "missing direction at 5 knots"
    assert (
        report("///15G25KT").wind()
        == "missing direction at 15 knots, gusting to 25 knots"
    )
    assert report("/////KT").wind() == "missing"
    assert report("000//KT").wind() == "missing"
    assert report("/////").wind() == "missing"

    assert report("09010G//KT").wind_gust is None
    assert report("09010GMKT").wind_gust is None
    assert report("09010GMMKT").wind_gust is None
    assert report("09010G7KT").wind_gust.value() == 7

    assert report("MMM00KT").wind() == "calm"
    assert report("MMM05KT").wind() == "missing direction at 5 knots"
    assert report("VRB05KT").wind() == "variable at 5 knots"
    assert report("MMMMMKT").wind() == "missing"
    assert report("000MMKT").wind() == "missing"
    assert report("MMMMM").wind() == "missing"
    assert report("MMMMMGMMKT").wind() == "missing"
    assert report("MMMMMG01KT").wind() == "missing"


def test_issue139_no_wind_unit():
    """Check the default wind speed units for international sites."""
    report = Metar.Metar("CXXX 101651Z 09010G20")
    assert report.wind_speed.string() == "10 mps"


def test_issue51_strict():
    """Check that setting strict=False prevents a ParserError"""
    with warnings.catch_warnings(record=True) as w:
        report = Metar.Metar(sta_time + "90010KT", strict=False)
    assert len(w) == 1
    assert report.wind_speed is None


def test_142_parseWind_illegal():
    """Check rejection of illegal wind groups."""
    raisesParserError(sta_time + "90010KT")
    raisesParserError(sta_time + "9010KT")
    raisesParserError(sta_time + "09010 KT")
    raisesParserError(sta_time + "09010FPS")
    raisesParserError(sta_time + "09010MPH")
    raisesParserError(sta_time + "00///KT")
    raisesParserError(sta_time + "VAR10KT")
    raisesParserError(sta_time + "21010KT 180-240")
    raisesParserError(sta_time + "123UnME")


def test_150_parseVisibility():
    """Check parsing of visibility groups."""

    def report(vis_group):
        """(Macro) Return Metar object for a report with the vis group."""
        return Metar.Metar(sta_time + "09010KT " + vis_group)

    def report_nowind(vis_group):
        """(Macro) Return Metar object for a report containing the given
        visibility group, without a preceeding wind group.
        """
        return Metar.Metar(sta_time + vis_group)

    assert report("10SM").vis.value() == 10
    assert report("10SM").vis_dir is None
    assert report("10SM").max_vis is None
    assert report("10SM").max_vis_dir is None
    assert report("10SM").visibility() == "10 miles"

    assert report("3/8SM").vis.value() == 0.375
    assert report("3/8SM").vis_dir is None
    assert report("3/8SM").max_vis is None
    assert report("3/8SM").max_vis_dir is None
    assert report("3/8SM").visibility() == "3/8 miles"

    assert report("1 3/4SM").vis.value() == 1.75
    assert report("1 3/4SM").vis_dir is None
    assert report("1 3/4SM").max_vis is None
    assert report("1 3/4SM").max_vis_dir is None
    assert report("1 3/4SM").visibility() == "1 3/4 miles"

    assert report("5000").vis.value() == 5000
    assert report("5000").vis_dir is None
    assert report("5000").visibility() == "5000 meters"
    assert report("5000M").visibility() == "5000 meters"

    assert report_nowind("5000").vis.value() == 5000
    assert report_nowind("1000W 3000").vis.value() == 1000
    assert report_nowind("1000 3000NE").vis.value() == 1000

    assert report("CAVOK").vis.value() == 10000
    assert report("CAVOK").vis_dir is None
    assert report("CAVOK").max_vis is None
    assert report("CAVOK").max_vis_dir is None
    assert report("CAVOK").visibility(), "10000 meters"

    assert report("1000W 3000").vis.value() == 1000
    assert report("1000W 3000").vis_dir.value() == 270
    assert report("1000W 3000").max_vis.value() == 3000
    assert report("1000W 3000").max_vis_dir is None
    assert report("1000W 3000").visibility() == "1000 meters to W; 3000 meters"

    assert report("1000 3000NE").vis.value() == 1000
    assert report("1000 3000NE").vis_dir is None
    assert report("1000 3000NE").max_vis.value() == 3000
    assert report("1000 3000NE").max_vis_dir.value() == 45
    ans = "1000 meters; 3000 meters to NE"
    assert report("1000 3000NE").visibility() == ans

    assert report("5KM").vis.value() == 5
    assert report("5KM").vis_dir is None
    assert report("5KM").visibility() == "5.0 km"

    assert report("5000E").vis.value() == 5000
    assert report("5000E").visibility() == "5000 meters to E"

    assert report("7000NDV").vis.value() == 7000
    assert report("7000NDV").vis_dir is None
    assert report("7000NDV").visibility() == "7000 meters"

    assert report("M1000").vis.value() == 1000
    assert report("M1000").visibility() == "less than 1000 meters"

    assert report("P6000").vis.value() == 6000
    assert report("P6000").visibility() == "greater than 6000 meters"


def test_fractional_visibility_mile_aliases():
    report = Metar.Metar(
        "KJFK 121200Z 00000KT M1/4SM FG VV002 02/02 A3000",
        month=4,
        year=2024,
        strict=True,
    )
    assert report.vis.value("MI") == 0.25
    assert report.vis.value("FT") == pytest.approx(1320)
    assert report.visibility("SM") == "less than 1/4 miles"
    assert report.visibility("MI") == "less than 1/4 miles"


def test_issue212_missing_visibility():
    """Check that a missing visibility group (////) is not read as 10000 meters."""

    def report(vis_group):
        """(Macro) Return Metar object for a report with the vis group."""
        return Metar.Metar("LIMY 151255Z AUTO VRB02KT " + vis_group + " 21/14 Q1012")

    assert report("////").vis is None
    assert report("////").visibility() == "missing"
    assert report("////NDV").vis is None
    assert report("1000 ////").vis.value() == 1000
    assert report("1000 ////").max_vis is None
    assert report("9999").visibility() == "greater than 10000 meters"


def test_151_parseVisibility_direction():
    """Check parsing of compass headings visibility groups."""

    def report(vis_group):
        """(Macro) Return Metar object for a report given vis group."""
        return Metar.Metar(sta_time + "09010KT " + vis_group)

    assert report("5000N").vis_dir.compass() == "N"
    assert report("5000N").vis_dir.value() == 0
    assert report("5000NE").vis_dir.compass() == "NE"
    assert report("5000NE").vis_dir.value() == 45
    assert report("5000E").vis_dir.compass() == "E"
    assert report("5000E").vis_dir.value() == 90
    assert report("5000SE").vis_dir.compass() == "SE"
    assert report("5000SE").vis_dir.value() == 135
    assert report("5000S").vis_dir.compass() == "S"
    assert report("5000S").vis_dir.value() == 180
    assert report("5000SW").vis_dir.compass() == "SW"
    assert report("5000SW").vis_dir.value() == 225
    assert report("5000W").vis_dir.compass() == "W"
    assert report("5000W").vis_dir.value() == 270
    assert report("5000NW").vis_dir.compass() == "NW"
    assert report("5000NW").vis_dir.value() == 315


def test_152_parseVisibility_with_following_temperature():
    """Check parsing of visibility groups followed immediately by a group."""

    def report(vis_group):
        """(Macro) Return Metar object for a report given visibility group."""
        return Metar.Metar(sta_time + "09010KT " + vis_group)

    assert report("CAVOK 02/01").vis.value() == 10000
    assert report("CAVOK 02/01").vis_dir is None
    assert report("CAVOK 02/01").max_vis is None
    assert report("CAVOK 02/01").temp.value() == 2.0
    assert report("CAVOK 02/01").dewpt.value() == 1.0

    assert report("5000 02/01").vis.value() == 5000
    assert report("5000 02/01").vis_dir is None
    assert report("5000 02/01").max_vis is None
    assert report("5000 02/01").temp.value() == 2.0
    assert report("5000 02/01").dewpt.value() == 1.0


def test_290_ranway_state():
    """Check parsing of runway state groups."""

    def report(runway_state):
        """(Macro) Return Metar object for  given runway state group"""
        sample_metar = (
            "EGNX 191250Z VRB03KT 9999 -RASN FEW008 SCT024 " "BKN046 M01/M03 Q0989 "
        )
        return Metar.Metar(sample_metar + " " + runway_state)

    assert report("09690692 27550591").temp.value() == -1.0
    assert report("09690692 27550591").remarks() == ""

    assert report("09SNOCLO").remarks() == ""
    assert report("09CLRD//").remarks() == ""

    assert report("R/SNOCLO").remarks() == ""
    assert report("R09/CLRD//").remarks() == ""

    assert report("R01R/SNOCLO ").remarks() == ""


def test_295_sea_surface():
    """Check that sea-surface temperature and state groups are accepted."""

    def report(sea_group):
        """(Macro) Return Metar object for a report given a sea-surface group."""
        return Metar.Metar(sta_time + "28044KT 9999 BKN024/// 08/03 Q0987 " + sea_group)

    for sea_group in [
        "W10/S5",
        "W10/H17",
        "W12/H75",
        "W10/H120",
        "WM01/S6",
        "W12/S/",
        "W///S6",
        "W///H31",
        "W09///",
        "W///H///",
    ]:
        m = report(sea_group)
        assert m.decode_completed
        assert m.press.value() == 987
        assert m.weather == []
        assert m.remarks() == ""

    # Between the recent weather and the trend, as in ICAO Annex 3
    m = report("RESHRA W09/S6 TEMPO 3000 SHRA")
    assert m.recent == [("", "SH", "RA", None, None)]
    assert m.trend() == "TEMPO 3000 SHRA"

    for invalid in ["W10", "W10/", "W10/17", "W10/X5"]:
        with pytest.raises(Metar.ParserError):
            report(invalid)


def test_300_parseTrend():
    """Check parsing of trend forecasts."""

    def report(trend_group, remarks=""):
        """(Macro)
        Return Metar object for a report containing the given trend
        forecast and remarks.
        """
        sample_metar = sta_time + "09010KT 10SM -SN OVC020 23/05 Q1001"
        return Metar.Metar(sample_metar + " " + trend_group + " " + remarks)

    assert report("TEMPO FM0306 BKN030CU").trend() == "TEMPO FM0306 BKN030CU"
    assert report("TEMPO FM0306 BKN030CU").temp.value() == 23.0
    assert report("TEMPO FM0306 BKN030CU").remarks() == ""

    assert report("BECMG 0306 VRB06KT").trend() == "BECMG 0306 VRB06KT"
    assert report("FCST AT0327 +FC").trend() == "FCST AT0327 +FC"

    assert report("TEMPO 0306 1/2SM").trend() == "TEMPO 0306 1/2SM"
    ans = "TEMPO FM0306 TL0345 01030G50KT"
    assert report(ans).trend() == ans

    assert report("TEMPO 0306 RMK 402500072").trend() == "TEMPO 0306"
    assert report("TEMPO 0306 RMK 402500072").max_temp_24hr.value() == 25.0


@pytest.mark.parametrize(
    "trend",
    [
        "FM2200 15008KT CAVOK",
        "FM1830 20010KT 4000 SHRA BKN010 FM1915 18012KT 8000 SHRA SCT015",
        "FM1830 20010KT 9999 TEMPO FM1900 TL2000 4000 SHRA",
    ],
)
def test_issue75_trend_starting_with_fm(trend):
    """A trend can start with its FM time group, without BECMG or TEMPO."""
    code = f"METAR YMML 221830Z 22013KT 9999 FEW009 BKN011 11/08 Q1027 {trend}"
    m = Metar.Metar(code + " RMK AO2")
    assert m.decode_completed
    assert m.trend() == trend
    assert m.remarks() == "Automated station (type 2)"

    # The forecast must not change the observed values.
    assert m.wind() == "SW at 13 knots"
    assert m.vis.value() == 10000
    assert m.press.value("HPA") == 1027
    assert m.present_weather() == ""
    assert len(m.sky) == 2


@pytest.mark.parametrize(
    "code, trend",
    [
        ("EGVO 080650Z 22007KT 4000 -RADZ OVC003 16/16 Q1019 YLO2", ""),
        (
            "EGUW 080750Z 22009KT 9999 FEW008 BKN012 BKN090 19/15 Q1018 GRN "
            "TEMPO 4000 -RADZ SCT005 YLO1",
            "TEMPO 4000 -RADZ SCT005 YLO1",
        ),
        (
            "SPECI EGVO 210017Z 22026G40KT 1000 +RA SCT010 BKN020 OVC028 17/16 "
            "Q0997 AMB TEMPO 5000 -RA GRN",
            "TEMPO 5000 -RA GRN",
        ),
        (
            "METAR ETSH 291120Z 34004KT 9999 BKN005 BKN020 03/02 Q1025 BLACKYLO",
            "",
        ),
        (
            "METAR EGYM 010850Z 08014KT 2500 -SN FEW015 BKN020 M04/M06 Q1007 "
            "BLACKYLO1 NOSIG",
            "NOSIG",
        ),
        (
            "METAR EGXC 180150Z 08021KT 1500 -SN -BLSN OVC030 M02/M03 Q1011 "
            "BLACKAMB",
            "",
        ),
    ],
)
def test_yellow_and_amber_color_codes(code, trend):
    """Yellow and amber are accepted like the other military color codes."""
    m = Metar.Metar(code)
    assert m.decode_completed
    assert m.trend() == trend


@pytest.mark.parametrize("group", ["YLO3", "YLO12", "AMB1", "AMBER"])
def test_invalid_color_codes(group):
    """Groups that only start like a color code are still rejected."""
    raisesParserError(sta_time + "09010KT 9999 OVC020 13/05 Q1001 " + group)


def test_snowdepth():
    """Check parsing of 4/ group snowdepth"""
    sample_metar = (
        "KDOV 040558Z 23004KT 1 1/2SM R01/2800FT -SN BR "
        "OVC006 M01/M01 A3015 RMK AO2A SLP213 P0000 4/001 "
        "60010 T10071007 10017 "
        "21009 55016 VISNO RWY19 CHINO RWY19 $"
    )
    m = Metar.Metar(sample_metar)
    assert m.snowdepth.value() == 1


def test_310_parse_sky_conditions():
    """Check parsing of sky conditions."""

    def report(sky_conditions):
        """(Macro) Return Metar object for the given sky conditions."""
        sample_metar = "{} 14005KT 6000 {} M05/M10 Q1018".format(
            sta_time, sky_conditions
        )
        return Metar.Metar(sample_metar)

    assert report("SCT030").sky_conditions() == "scattered clouds at 3000 feet"
    assert report("BKN001").sky_conditions() == "broken clouds at 100 feet"
    assert report("OVC008").sky_conditions() == "overcast at 800 feet"
    ans = "overcast cumulonimbus at 1000 feet"
    assert report("OVC010CB").sky_conditions() == ans
    ans = "scattered towering cumulus at 2000 feet"
    assert report("SCT020TCU").sky_conditions() == ans
    ans = "broken cumulonimbus at 1500 feet"
    assert report("BKN015CB").sky_conditions() == ans
    ans = "a few clouds at 3000 feet"
    assert report("FEW030").sky_conditions() == ans
    ans = "indefinite ceiling, vertical visibility to 100 feet"
    assert report("VV001").sky_conditions() == ans
    assert report("SKC").sky_conditions() == "clear"
    assert report("CLR").sky_conditions() == "clear"
    assert report("NSC").sky_conditions() == "clear"


def test_not_strict_mode():
    """Test the strict attribute on parsing."""
    # This example metar has an extraneous 'M' in it, but the rest is fine
    # Let's make sure that we can activate a non-strict mode, and flag that
    # there are unparsed portions
    code = "K9L2 100958Z AUTO 33006KT 10SM CLR M A3007 RMK AO2 SLPNO FZRANO $"
    raisesParserError(code)

    with warnings.catch_warnings(record=True) as w:
        report = Metar.Metar(code, strict=False)
    assert len(w) == 1

    assert not report.decode_completed
    assert report.cycle == 10
    assert report.mod == "AUTO"
    assert not report.recent
    assert report.station_id == "K9L2"
    assert report.vis.value() == 10
    assert report.sky_conditions() == "clear"


def test_cor_auto_mod():
    """Test parsing of a COR AUTO Metar."""
    code = (
        "METAR KADW 252356Z COR AUTO 10008KT 10SM CLR 19/11 A2986 "
        "RMK AO2 SLP117 T01880111 10230 20188 50004 $ COR 0007="
    )
    m = Metar.Metar(code, year=2019)

    assert m.mod == 'COR AUTO'


def test_slp_outside_remarks():
    """
    Test parsing of a METAR that lists sea level pressure after the altimeter
    setting instead of in the remarks.
    """

    code = (
        "METAR KCOF 191855Z 18015G22KT 7SM FEW049 SCT300 28/18 A3001 SLP162 "
        "RMK WND DATA ESTMD"
    )
    m = Metar.Metar(code, year=2007)
    m.press_sea_level.value() == 1016.2


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("KSUX 301552Z 31013KT 10SM CLR M21/M24 A3091 RMK AO2 SLP500", 1050.0),
        # Bering Sea low on 31 December 2020
        ("PASY 312159Z 13007KT 2SM OVC014 02/02 A2730 RMK AO2A SLP248", 924.8),
        ("PASY 311018Z 10052G65KT 3SM OVC007 00/00 A2802 RMK AO2 SLP492", 949.2),
        ("PADK 310056Z 00000KT 10SM SCT070 01/M03 A2954 RMK AO2 SLP002", 1000.2),
        # Montana high on 22 December 2022
        ("KGTF 220053Z 21008KT 3SM OVC025 M33/M35 A3056 RMK AO2 SLP495", 1049.5),
        ("KGTF 221353Z 22014KT 10SM SCT025 M33/M36 A3066 RMK AO2 SLP540", 1054.0),
        # without an altimeter setting
        ("KGTF 221353Z 22014KT 10SM SCT025 M33/M36 RMK AO2 SLP490", 1049.0),
        ("KGTF 221353Z 22014KT 10SM SCT025 M33/M36 RMK AO2 SLP540", 954.0),
    ],
)
def test_issue12_extreme_sea_level_pressure(code, expected):
    """Test SLP values that need the altimeter setting to be decoded."""
    report = Metar.Metar(code, month=12, year=2022)
    assert report.press_sea_level.value("HPA") == pytest.approx(expected)


def test_wind_after_sky():
    """
    Test parsing of a METAR that lists wind after the sky groups
    """

    code = (
        "METAR KCOF 281855Z FEW029TCU FEW040 SCT250 09008KT 7SM 32/25 A3008 "
        "RMK VIRGA E TCU NE AND DSNT ALQDS SLP186"
    )
    m = Metar.Metar(code, year=2007)

    assert m.wind_dir.value() == 90
    assert m.wind_speed.value() == 8

def test_issue136_temperature():
    raisesParserError("METAR EDDM 022150Z 26006KT CAVOK 201/16")


@pytest.mark.parametrize(
    ("temperature_group", "expected_temp", "expected_dewpt"),
    [
        # A bare M means missing; M followed by digits remains a negative value.
        ("32/M", 32.0, None),
        ("M/32", None, 32.0),
        ("M/M", None, None),
        ("M05/M02", -5.0, -2.0),
        ("M05/M", -5.0, None),
        ("M/M02", None, -2.0),
        ("M///", None, None),
        ("///M", None, None),
        ("MM/XX", None, None),
    ],
)
def test_issue146_m_missing(temperature_group, expected_temp, expected_dewpt):
    report = Metar.Metar(
        "METAR KSMF 270400Z 18005KT 50SM CLR %s A2968" % temperature_group
    )
    assert report.decode_completed
    assert (
        report.temp.value() if report.temp is not None else None
    ) == expected_temp
    assert (
        report.dewpt.value() if report.dewpt is not None else None
    ) == expected_dewpt


def test_issue146_original_report():
    report = Metar.Metar(
        "KSMF 270400Z 18005KT 50SM CLR 32/M A2968 RMK SLPNO T0322////"
    )
    assert report.decode_completed
    assert report.temp.value() == 32.0
    assert report.dewpt is None


@pytest.mark.parametrize("temperature_group", ["M//", "//M"])
def test_issue146_m_missing_rejects_incomplete_groups(temperature_group):
    # Truncated missing markers should not be accepted as complete groups.
    raisesParserError(
        "METAR KSMF 270400Z 18005KT 50SM CLR %s A2968" % temperature_group
    )


def test_windshear_runway_identifier():
    code = "METAR EDDH 300720Z WS R23"
    m = Metar.Metar(code, month=1, year=2022)
    assert len(m.windshear) == 1
    assert m.windshear[0] == "23"

    code = "METAR EFHK 151350Z WS RWY22L"
    m = Metar.Metar(code)
    assert len(m.windshear) == 1
    assert m.windshear[0] == "22L"


def test_present_weather_others():
    # PO, sand whirls
    code = "VEIM 301200Z 16007KT 7000 PO SCT018 31/27 Q1007 NOSIG"
    m = Metar.Metar(code, month=8, year=2023)
    assert m.present_weather() == 'sand whirls'

    # SQ, squalls
    code = "VEIM 301200Z 16007KT 7000 SQ SCT018 31/27 Q1007 NOSIG"
    m = Metar.Metar(code, month=8, year=2023)
    assert m.present_weather() == 'squalls'

    # FC, funnel cloud
    code = "VEIM 301200Z 16007KT 7000 FC SCT018 31/27 Q1007 NOSIG"
    m = Metar.Metar(code, month=8, year=2023)
    assert m.present_weather() == 'funnel cloud'

    # SS, sandstorm
    code = "VEIM 301200Z 16007KT 7000 SS SCT018 31/27 Q1007 NOSIG"
    m = Metar.Metar(code, month=8, year=2023)
    assert m.present_weather() == 'sandstorm'

    # DS, dust storm
    code = "VEIM 301200Z 16007KT 7000 DS SCT018 31/27 Q1007 NOSIG"
    m = Metar.Metar(code, month=8, year=2023)
    assert m.present_weather() == 'dust storm'

    # NSW, No significant weather
    code = "VEIM 301200Z 16007KT 7000 NSW SCT018 31/27 Q1007 NOSIG"
    m = Metar.Metar(code, month=8, year=2023)
    assert m.present_weather() == 'no significant weather'


def _fixed_now(monkeypatch, when):
    """Pin Metar's clock so date inference does not depend on the run date."""
    import types

    class _FixedNow(datetime):
        @classmethod
        def now(cls, tz=None):
            return when.replace(tzinfo=tz)

    monkeypatch.setattr(
        Metar, "datetime", types.SimpleNamespace(datetime=_FixedNow, timezone=timezone)
    )


def test_issue167_day_not_in_previous_month(monkeypatch):
    """A METAR carries only the day, so the month is inferred.

    Stepping back exactly one month can land on a date that does not exist: a
    report for the 31st, read on March 5th, became February 31st and raised
    ``day is out of range for month``.
    """
    _fixed_now(monkeypatch, datetime(2026, 3, 5, 12, 0))
    code = "KUAO {}0053Z AUTO 31009KT 10SM -RA FEW046 BKN055 OVC070 05/00 A2980"

    # February has no 31st or 30th, so these reports are January's.
    assert Metar.Metar(code.format(31)).time == datetime(2026, 1, 31, 0, 53)
    assert Metar.Metar(code.format(30)).time == datetime(2026, 1, 30, 0, 53)
    # The 28th exists in February, still the nearest past match.
    assert Metar.Metar(code.format(28)).time == datetime(2026, 2, 28, 0, 53)
    # A day already past in the current month is untouched.
    assert Metar.Metar(code.format("04")).time == datetime(2026, 3, 4, 0, 53)


def test_issue167_one_step_back_is_always_enough(monkeypatch):
    """Every day of every month resolves to a real date within one step.

    Every 30-day month and February is preceded by a 31-day month, so the
    inferred month never needs to walk back further than once. This checks the
    claim rather than asserting it: 2024 is a leap year, 2026 is not.
    """
    code = "KUAO {:02d}0053Z AUTO 31009KT 10SM -RA FEW046 BKN055 OVC070 05/00 A2980"
    for year in (2024, 2026):
        for month in range(1, 13):
            for now_day in (1, 15, 28):
                _fixed_now(monkeypatch, datetime(year, month, now_day, 12, 0))
                for day in range(1, 32):
                    observed = Metar.Metar(code.format(day)).time
                    assert observed.day == day
                    assert observed <= datetime(year, month, now_day, 12, 0)


def test_issue167_explicit_month_still_raises(monkeypatch):
    """An explicit month is the caller's assertion, so a bad date stays an error."""
    _fixed_now(monkeypatch, datetime(2026, 3, 5, 12, 0))
    with pytest.raises(Metar.ParserError):
        Metar.Metar(
            "KUAO 310053Z AUTO 31009KT 10SM -RA FEW046 BKN055 OVC070 05/00 A2980",
            month=2,
            year=2026,
        )


def test_issue167_impossible_day_still_raises(monkeypatch):
    """A day of 32 is not a calendar problem to solve; it is bad input."""
    _fixed_now(monkeypatch, datetime(2026, 1, 15, 12, 0))
    with pytest.raises(Metar.ParserError):
        Metar.Metar("KUAO 320053Z AUTO 31009KT 10SM -RA FEW046 BKN055 OVC070 05/00")


@pytest.mark.parametrize(
    "remark, present, absent",
    [
        ("21012", "6-hour min temp: -1.2 C", "6-hour max temp"),
        ("10011", "6-hour max temp: 1.1 C", "6-hour min temp"),
    ],
)
def test_string_reports_6hr_temps_independently(remark, present, absent):
    """The 6-hour max and min remark groups are reported on their own."""
    report = Metar.Metar(
        "METAR KEWR 111851Z 31015KT 10SM FEW050 M03/M17 A3020 RMK AO2 " + remark
    )
    mstring = report.string()
    assert present in mstring
    assert absent not in mstring


@pytest.mark.parametrize(
    "remark, attr",
    [
        ("P0000", "precip_1hr"),
        ("60000", "precip_6hr"),
        ("70000", "precip_24hr"),
    ],
)
def test_issue34_trace_precip_remarks(remark, attr):
    """A precipitation remark of all zeros is decoded as a trace."""
    report = Metar.Metar(
        "METAR KDOV 041158Z 23004KT 3SM -SN BR OVC006 M01/M01 A3015 RMK AO2 "
        + remark
    )
    precip = getattr(report, attr)
    assert precip.istrace()
    assert precip.value() == 0
    assert precip.string() == "Trace"
    assert report.string().count("Trace") == 1


def test_issue34_measurable_precip_is_not_trace():
    """A measurable amount is still reported as a number."""
    report = Metar.Metar(
        "METAR KDOV 041158Z 23004KT 3SM -SN BR OVC006 M01/M01 A3015 RMK AO2 "
        "P0001 60012"
    )
    assert not report.precip_1hr.istrace()
    assert report.precip_1hr.string() == "0.01in"
    assert report.precip_6hr.string() == "0.12in"


def test_present_weather_plus_fc_is_tornado():
    """+FC is a tornado or waterspout, not a heavy funnel cloud."""
    report = Metar.Metar("METAR KOKC 121856Z 27015KT 10SM +FC FEW050 20/10 A2992")
    assert report.present_weather() == "tornado"
    report = Metar.Metar("METAR KOKC 121856Z 27015KT 10SM FC FEW050 20/10 A2992")
    assert report.present_weather() == "funnel cloud"


@pytest.mark.parametrize(
    "code, expected",
    [
        ("METAR EKCH 121150Z AUTO 33009KT 9999 NCD 01/M04 Q1012", "clear"),
        ("METAR ENBL 121150Z 00000KT 9999 FEW/// M03/M04 Q1011", "a few clouds"),
        (
            "METAR EGHC 121150Z 26010KT 0050 -RADZ FG VV/// 12/12 Q1019",
            "indefinite ceiling",
        ),
        (
            "METAR EGPF 121150Z AUTO VRB02KT 3100 RA OVC007/// //////TCU 03/03 Q1010",
            "overcast at 700 feet; towering cumulus",
        ),
        (
            "METAR EGPF 121150Z AUTO VRB02KT 3100 RA FEW///CB 03/03 Q1010",
            "a few cumulonimbus",
        ),
        (
            "METAR EGPF 121150Z AUTO VRB02KT 3100 RA ///TCU 03/03 Q1010",
            "towering cumulus",
        ),
    ],
)
def test_sky_conditions_without_height(code, expected):
    """NCD and layers with a /// height are described without a height."""
    report = Metar.Metar(code)
    assert report.sky_conditions() == expected
    assert "None" not in report.string()


@pytest.mark.parametrize(
    "groups, weather, sky",
    [
        ("///", "", ""),
        ("//////", "", ""),
        ("/////////", "", ""),
        ("// //////", "", ""),
        ("-RA //////", "light rain", ""),
        ("FZFG /////////", "freezing fog", ""),
        ("////// //////CB", "", "cumulonimbus"),
        ("BKN012/// //////", "", "broken clouds at 1200 feet"),
    ],
)
def test_missing_cloud_group(groups, weather, sky):
    """Cloud groups of only slashes are missing clouds, not present weather."""
    report = Metar.Metar(f"METAR EHSC 311825Z AUTO 28032KT 9999 {groups} 08/03 Q0995")
    assert report.present_weather() == weather
    assert report.sky_conditions() == sky
    assert not any("///" in (group[2] or "") for group in report.weather)
    assert report.temp.value() == 8
    assert report.press.value() == 995


def test_missing_cloud_and_temperature_groups_keep_variable_wind():
    report = Metar.Metar("METAR UGMS 311830Z AUTO VRB01KT 9999 ////// ///// Q1021")
    assert report.wind() == "variable at 1 knots"
    assert report.temp is None
    assert report.weather == []
