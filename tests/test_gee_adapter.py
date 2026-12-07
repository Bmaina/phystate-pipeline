"""GEE adapter: parsing logic and error handling only. Live Earth Engine is NOT exercised here."""
import sys

import pytest

from phystate import Claim
from phystate.adapters import AdapterError, build_adapter
from phystate.adapters.gee import features_to_evidence
from phystate.schema import SourceKind

POLY = {"type": "Polygon", "coordinates": [[[-93.6, 42.0], [-93.59, 42.0], [-93.59, 42.01], [-93.6, 42.0]]]}


def feat(date, ndvi, valid=1.0):
    return {"properties": {"date": date, "ndvi": ndvi, "valid_fraction": valid}}


def test_features_become_daily_evidence_and_drop_nulls_and_cloudy():
    feats = [feat("2025-05-10", 0.3), feat("2025-05-10", 0.5), feat("2025-05-15", None),
             feat("2025-05-20", 0.6, valid=0.2), feat("2025-05-25", 0.7)]
    ev = features_to_evidence(feats, "s2", SourceKind.SATELLITE_OPTICAL, "ndvi", "ndvi", "index",
                              valid_key="valid_fraction", min_valid_fraction=0.5)
    assert [str(t) for t in ev.times] == ["2025-05-10", "2025-05-25"]
    assert ev.values[0] == pytest.approx(0.4)          # same-day scenes averaged


def test_empty_feature_list_gives_empty_evidence():
    ev = features_to_evidence([], "s2", SourceKind.SATELLITE_OPTICAL, "ndvi", "ndvi", "index")
    assert len(ev) == 0


def test_missing_earthengine_package_gives_actionable_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "ee", None)       # forces ImportError even if installed
    claim = Claim.from_dict({"claim_id": "c", "field_id": "F", "planting_date": "2025-05-01", "geometry": POLY})
    with pytest.raises(AdapterError, match="earthengine-api"):
        build_adapter({"adapter": "gee_sentinel2", "source_id": "s2"}).load(claim)


def test_adapters_are_registered():
    build_adapter({"adapter": "gee_sentinel2", "source_id": "s2"})
    build_adapter({"adapter": "gee_chirps", "source_id": "rain"})
