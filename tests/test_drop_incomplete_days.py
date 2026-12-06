"""De lopende dag hoort niet in de dagdata.

``totalHeatPerHour`` deelt de warmte van een dag door 24. Een dag die nog
bezig is, heeft om 06:30 (de dagelijkse analyse) pas een paar uur warmte en
kwam zo binnen als een zachte dag met weinig warmte. Tweakers 02-12-2026:
5,8 °C met 761 W gemiddeld, waar het huis die dag ~3 kW nodig had. Dat punt
stond in de warmteverliesfit, de COP-wolk en de COP-prestatie.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from custom_components.quatt_stooklijn.analysis.quatt import drop_incomplete_days


def _daily(dates):
    return pd.DataFrame(
        {"totalHeatPerHour": [3000.0] * len(dates)},
        index=pd.to_datetime(dates),
    )


class TestLopendeDag:
    def test_vandaag_valt_weg(self):
        df = _daily(["2026-11-30", "2026-12-01", "2026-12-02"])

        uit = drop_incomplete_days(df, date(2026, 12, 2))

        assert [d.strftime("%Y-%m-%d") for d in uit.index] == ["2026-11-30", "2026-12-01"]

    def test_gisteren_blijft(self):
        """Gisteren is compleet, ook als de analyse vlak na middernacht draait."""
        df = _daily(["2026-12-01"])

        assert len(drop_incomplete_days(df, date(2026, 12, 2))) == 1

    def test_datum_in_de_toekomst_valt_ook_weg(self):
        df = _daily(["2026-12-01", "2026-12-03"])

        uit = drop_incomplete_days(df, date(2026, 12, 2))

        assert list(uit.index) == [pd.Timestamp("2026-12-01")]

    def test_index_als_tekst_werkt_ook(self):
        """De cloud-tak en de recorder-tak hebben niet altijd hetzelfde indextype."""
        df = pd.DataFrame({"totalHeatPerHour": [1.0, 2.0]}, index=["2026-12-01", "2026-12-02"])

        uit = drop_incomplete_days(df, date(2026, 12, 2))

        assert list(uit.index) == ["2026-12-01"]

    def test_onleesbare_datum_blijft_staan(self):
        """Wat niet als datum te lezen is, gooien we niet stil weg; dat beslist
        de stap die er verder mee rekent."""
        df = pd.DataFrame({"totalHeatPerHour": [1.0, 2.0]}, index=["2026-12-01", "geen datum"])

        assert len(drop_incomplete_days(df, date(2026, 12, 2))) == 2

    def test_leeg_blijft_leeg(self):
        assert drop_incomplete_days(pd.DataFrame(), date(2026, 12, 2)).empty
