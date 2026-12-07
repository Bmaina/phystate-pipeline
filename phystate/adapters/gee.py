"""Google Earth Engine adapters (optional): Sentinel-2 NDVI and CHIRPS rainfall for a claim polygon.

STATUS: written and unit-tested for the parsing logic only. NOT yet exercised against live
Earth Engine. Expect to need small fixes on the first real run, and please report them.

Requirements
------------
    pip install "phystate[gee]"        # installs earthengine-api
    earthengine authenticate           # or ee.Authenticate() in a notebook
    a Google Cloud project registered for Earth Engine

The claim must carry a GeoJSON `geometry` (the field polygon). Spec keys
-----------------------------------------------------------------------
gee_sentinel2
    adapter      "gee_sentinel2"
    source_id    label used in the result
    ee_project   your Earth Engine / Google Cloud project id
    collection   default "COPERNICUS/S2_SR_HARMONIZED"
    scale_m      default 10
    max_cloud_pct          scene-level cloud filter, default 80
    min_valid_fraction     drop dates where fewer pixels are clear, default 0.5
    lookback_days_before_planting   default 30
    Cloud masking uses the Scene Classification Layer (SCL classes 3, 8, 9, 10 removed:
    cloud shadow, medium and high cloud probability, thin cirrus), the same classes the
    VegFormer pipeline masks.

gee_chirps
    adapter      "gee_chirps"   (daily rainfall, ~5 km: coarse, see README limitations)
    source_id, ee_project, lookback_days_before_planting as above
"""

from __future__ import annotations

from datetime import timedelta

import numpy as np

from ..schema import Claim, Evidence, SourceKind
from .base import AdapterError, EvidenceAdapter
from .registry import register_adapter

S2_DEFAULT = "COPERNICUS/S2_SR_HARMONIZED"
SCL_MASKED_CLASSES = (3, 8, 9, 10)


# ----------------------------------------------------------------------------
# Pure parsing helpers (unit-tested without Earth Engine)
# ----------------------------------------------------------------------------
def features_to_evidence(features: list, source_id: str, kind: SourceKind, variable: str,
                         value_key: str, units: str, valid_key: str = None,
                         min_valid_fraction: float = 0.0) -> Evidence:
    """Turn an Earth Engine FeatureCollection.getInfo()['features'] list into Evidence.

    Each feature is expected to look like {"properties": {"date": "YYYY-MM-DD", value_key: float,
    optional valid_key: float}}. Features with a null value or too few valid pixels are dropped.
    Several scenes on the same date are averaged.
    """
    by_day = {}
    for f in features:
        props = f.get("properties", {})
        val, day = props.get(value_key), props.get("date")
        if val is None or day is None:
            continue
        if valid_key is not None:
            vf = props.get(valid_key)
            if vf is None or vf < min_valid_fraction:
                continue
        by_day.setdefault(day, []).append(float(val))
    days = sorted(by_day)
    return Evidence(
        source_id, kind, variable,
        np.array(days, dtype="datetime64[D]"), np.array([float(np.mean(by_day[d])) for d in days]),
        units=units, meta={"adapter": "google_earth_engine"},
    )


def _need_ee():
    try:
        import ee  # noqa: WPS433
    except ImportError as exc:
        raise AdapterError(
            "Google Earth Engine adapters need the earthengine-api package: pip install 'phystate[gee]' "
            "(then authenticate with `earthengine authenticate`)"
        ) from exc
    return ee


def _init(ee, project):
    try:
        ee.Initialize(project=project) if project else ee.Initialize()
    except Exception as exc:  # EE raises several error types
        raise AdapterError(
            f"could not initialise Earth Engine ({exc}). Run `earthengine authenticate` and check that "
            "'ee_project' is a Google Cloud project registered for Earth Engine."
        ) from exc


def _geometry(ee, claim: Claim):
    if not claim.geometry:
        raise AdapterError("Earth Engine adapters need the claim to include a GeoJSON 'geometry' (field polygon)")
    return ee.Geometry(claim.geometry)


def _window(claim: Claim, lookback: int):
    start = claim.planting_date - timedelta(days=lookback)
    end = (claim.as_of or claim.planting_date + timedelta(days=300)) + timedelta(days=1)
    return start.isoformat(), end.isoformat()


# ----------------------------------------------------------------------------
# Adapters
# ----------------------------------------------------------------------------
@register_adapter("gee_sentinel2")
class GeeSentinel2(EvidenceAdapter):
    def load(self, claim: Claim) -> list:
        cfg = self.config
        for key in ("source_id",):
            if key not in cfg:
                raise AdapterError(f"gee_sentinel2 adapter needs '{key}'")
        ee = _need_ee()
        _init(ee, cfg.get("ee_project"))
        geom = _geometry(ee, claim)
        start, end = _window(claim, int(cfg.get("lookback_days_before_planting", 30)))
        scale = float(cfg.get("scale_m", 10))

        col = (ee.ImageCollection(cfg.get("collection", S2_DEFAULT))
               .filterBounds(geom).filterDate(start, end)
               .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", float(cfg.get("max_cloud_pct", 80)))))

        def per_image(img):
            scl = img.select("SCL")
            clear = ee.Image(1)
            for c in SCL_MASKED_CLASSES:
                clear = clear.And(scl.neq(c))
            ndvi = img.normalizedDifference(["B8", "B4"]).rename("ndvi").updateMask(clear)
            stats = ndvi.reduceRegion(reducer=ee.Reducer.median(), geometry=geom, scale=scale,
                                      maxPixels=int(1e9), bestEffort=True)
            valid = clear.rename("v").reduceRegion(reducer=ee.Reducer.mean(), geometry=geom, scale=scale,
                                                   maxPixels=int(1e9), bestEffort=True)
            return ee.Feature(None, {"date": img.date().format("YYYY-MM-dd"),
                                     "ndvi": stats.get("ndvi"), "valid_fraction": valid.get("v")})

        try:
            feats = ee.FeatureCollection(col.map(per_image)).getInfo()["features"]
        except Exception as exc:
            raise AdapterError(f"Earth Engine request failed: {exc}") from exc

        ev = features_to_evidence(feats, cfg["source_id"], SourceKind.SATELLITE_OPTICAL, "ndvi", "ndvi",
                                  "index", valid_key="valid_fraction",
                                  min_valid_fraction=float(cfg.get("min_valid_fraction", 0.5)))
        if len(ev) == 0:
            self.warnings.append(f"{cfg['source_id']}: no clear Sentinel-2 observations returned for this polygon and period")
        return [ev]


@register_adapter("gee_chirps")
class GeeChirps(EvidenceAdapter):
    def load(self, claim: Claim) -> list:
        cfg = self.config
        if "source_id" not in cfg:
            raise AdapterError("gee_chirps adapter needs 'source_id'")
        ee = _need_ee()
        _init(ee, cfg.get("ee_project"))
        geom = _geometry(ee, claim)
        start, end = _window(claim, int(cfg.get("lookback_days_before_planting", 30)))
        col = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(start, end)

        def per_image(img):
            stats = img.select("precipitation").reduceRegion(reducer=ee.Reducer.mean(), geometry=geom,
                                                             scale=5566, maxPixels=int(1e9), bestEffort=True)
            return ee.Feature(None, {"date": img.date().format("YYYY-MM-dd"), "rain_mm": stats.get("precipitation")})

        try:
            feats = ee.FeatureCollection(col.map(per_image)).getInfo()["features"]
        except Exception as exc:
            raise AdapterError(f"Earth Engine request failed: {exc}") from exc
        return [features_to_evidence(feats, cfg["source_id"], SourceKind.WEATHER, "rain_mm", "rain_mm", "mm")]
