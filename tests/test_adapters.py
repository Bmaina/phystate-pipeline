import json

import pytest

from phystate import Claim
from phystate.adapters import AdapterError, EvidenceAdapter, build_adapter, register_adapter
from phystate.schema import Evidence, SourceKind

CLAIM = Claim.from_dict({"claim_id": "c1", "field_id": "F1", "planting_date": "2025-05-01"})


def spec(path, **kw):
    base = {"adapter": "tabular", "source_id": "s", "source_kind": "satellite_optical", "path": str(path),
            "variables": {"ndvi": "ndvi"}}
    base.update(kw)
    return base


def load(s):
    a = build_adapter(s)
    return a.load(CLAIM), a.warnings


def test_csv_wide_filters_by_field(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("date,field_id,ndvi\n2025-05-01,F1,0.2\n2025-05-06,F1,0.3\n2025-05-01,F2,0.9\n")
    ev, _ = load(spec(p, field_col="field_id"))
    assert len(ev) == 1 and len(ev[0]) == 2 and list(ev[0].values) == [0.2, 0.3]


def test_tsv_and_custom_time_format(tmp_path):
    p = tmp_path / "a.tsv"
    p.write_text("when\tndvi\n01/05/2025\t0.25\n06/05/2025\t0.35\n")
    ev, _ = load(spec(p, time_col="when", time_format="%d/%m/%Y"))
    assert str(ev[0].times[0]) == "2025-05-01" and len(ev[0]) == 2


def test_json_records_and_plain_list(tmp_path):
    rows = [{"date": "2025-05-01", "ndvi": 0.2}, {"date": "2025-05-02", "ndvi": 0.3}]
    p1, p2 = tmp_path / "a.json", tmp_path / "b.json"
    p1.write_text(json.dumps({"records": rows}))
    p2.write_text(json.dumps(rows))
    assert len(load(spec(p1))[0][0]) == 2 and len(load(spec(p2))[0][0]) == 2


def test_jsonl_hourly_aggregated_to_daily(tmp_path):
    p = tmp_path / "a.jsonl"
    lines = [{"date": "2025-05-01T00:00:00Z", "ndvi": 0.2}, {"date": "2025-05-01T12:00:00Z", "ndvi": 0.4}]
    p.write_text("\n".join(json.dumps(x) for x in lines))
    ev, _ = load(spec(p))
    assert len(ev[0]) == 1 and ev[0].values[0] == pytest.approx(0.3)


def test_aggregate_sum_for_rain(tmp_path):
    p = tmp_path / "w.csv"
    p.write_text("date,r\n2025-05-01,2\n2025-05-01,3\n")
    ev, _ = load(spec(p, variables={"rain_mm": "r"}, aggregate={"rain_mm": "sum"}))
    assert ev[0].values[0] == 5.0


def test_long_layout_with_label_mapping(tmp_path):
    p = tmp_path / "l.csv"
    p.write_text("date,var,val\n2025-05-01,NDVI,0.2\n2025-05-01,RAIN,4\n")
    ev, _ = load(spec(p, layout="long", variable_col="var", value_col="val", variables={"NDVI": "ndvi", "RAIN": "rain_mm"}))
    assert sorted(e.variable for e in ev) == ["ndvi", "rain_mm"]


def test_quality_filter_and_warning(tmp_path):
    p = tmp_path / "q.csv"
    p.write_text("date,ndvi,q\n2025-05-01,0.2,0.9\n2025-05-02,0.3,0.1\n")
    ev, warns = load(spec(p, quality_col="q", min_quality=0.5))
    assert len(ev[0]) == 1 and any("below min_quality" in w for w in warns)


def test_no_rows_for_field_warns_not_crashes(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("date,field_id,ndvi\n2025-05-01,F2,0.2\n")
    ev, warns = load(spec(p, field_col="field_id"))
    assert ev == [] and any("no usable rows" in w for w in warns)


def test_bad_values_skipped_with_warning(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("date,ndvi\n2025-05-01,abc\n2025-05-02,0.3\nnot-a-date,0.4\n")
    ev, warns = load(spec(p))
    assert len(ev[0]) == 1 and any("unparseable" in w for w in warns)


@pytest.mark.parametrize("bad", [
    {"path": "/nonexistent/file.csv"},
    {"source_kind": "not_a_kind"},
    {"variables": {}},
])
def test_misconfiguration_raises_clear_error(tmp_path, bad):
    p = tmp_path / "a.csv"
    p.write_text("date,ndvi\n2025-05-01,0.2\n")
    with pytest.raises(AdapterError):
        load(spec(bad.get("path", p), **{k: v for k, v in bad.items() if k != "path"}))


def test_missing_column_names_what_was_found(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("date,other\n2025-05-01,0.2\n")
    with pytest.raises(AdapterError, match="missing column"):
        load(spec(p))


def test_unknown_adapter_name():
    with pytest.raises(AdapterError, match="unknown adapter"):
        build_adapter({"adapter": "nope"})


def test_custom_adapter_can_be_registered():
    @register_adapter("constant_test")
    class Const(EvidenceAdapter):
        def load(self, claim):
            return [Evidence("const", SourceKind.OTHER, "ndvi", ["2025-05-01"], [0.5])]

    ev = build_adapter({"adapter": "constant_test"}).load(CLAIM)
    assert len(ev) == 1 and ev[0].source_id == "const"
