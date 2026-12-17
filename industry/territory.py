"""Serving utility and balancing authority

`Territory` locates facilities in electric retail service territories and
chooses the serving utility and its balancing authority (decisions 11, 11b
and 12 in DESIGN.md).

Example
-------

    from industry import Territory
    territory = Territory(2022)
    print(territory.assign(state="DE",fips="10003",latitude=39.74,longitude=-75.55))

Method
------

  1. **Point.** A facility with coordinates is located in the HIFLD
     Electric Retail Service Territories polygons (ORNL; public domain).
     Every polygon that contains the point is a candidate.

  2. **ZIP code.** A facility without coordinates (or whose point is in no
     polygon) but with a ZIP code takes as candidates the utilities listed
     for that ZIP code in OpenEI's "U.S. Electric Utility Companies and
     Rates: Look-up by Zip Code" for the year (CC BY 4.0;
     `zip_lookup()`).

  3. **County.** A facility with neither takes as candidates the utilities
     that EIA-861 lists for its county (`eia.Form861Territory`), ranked by
     the share of the county's area their polygon covers (Census
     cartographic county boundaries).

  4. **Choice.** With one candidate it is the utility. With several, the
     candidates with `Bundled` or `Delivery` service in the state in EIA-861
     Sales to Ultimate Customers are preferred, then the one with the most
     industrial sales (for county candidates, the largest area share
     first). `territory_overlap` is true when there was more than one
     candidate, and `territory_utilities` lists them all as a
     `|`-delimited string of names sorted by EIA utility id.

  5. **BA.** The balancing authority with the most retail sales for the
     chosen utility in the state (`eia.Form861Sales`).

Caveats
-------

  - HIFLD Open closed in 2025 and its own service was removed; the final
    release (validated 2024-09-26) is read from the public NBAM copy, then
    the NASA mirror (`URLS`, tried in order). Territory changes after that
    date are not reflected.

  - When no endpoint serves at least `MIN_FEATURES` polygons, a warning
    is logged and facilities are assigned from ZIP codes and EIA-861 county
    listings only. The field names `ID` and `NAME` are matched without
    regard to case.

  - Some territory polygons are invalid (e.g., self-intersecting rings).
    When an area share cannot be computed from them, they are repaired with
    `shapely.make_valid()` for that calculation.

  - Facility coordinates may mark an address or a stack rather than the
    service point; facilities near a boundary may be assigned to a
    neighboring utility.

References
----------

  - https://www.epa.gov/egrid/maps (HIFLD Electric Retail Service Territories)

  - https://data.openei.org/submissions/5993 (ZIP code look-up, 2022)

  - https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html
"""

import io
import gzip
import json
import zipfile
import logging
import pandas as pd
import shapefile
from shapely import make_valid
from shapely.errors import GEOSException
from shapely.geometry import shape as make_shape, Point
from shapely.strtree import STRtree

from industry._cache import cache_entry, download

_logger = logging.getLogger(__file__)

class Territory: # pylint: disable=too-many-instance-attributes
    """Service territory lookup for a year

    Attributes
    ----------

      - `polygons`: `pd.DataFrame` of territories with columns `utility_id`,
        `name`, `geometry` (shapely)

      - `counties`: `pd.DataFrame` of county boundaries with columns `fips`,
        `geometry`

      - `listed`: `pd.DataFrame` of EIA-861 utility counties with columns
        `utility_id`, `state`, `fips`

      - `sales`: `pd.DataFrame` of EIA-861 sales with columns `utility_id`,
        `state`, `ba`, `service`, `ind_MWh`, `tot_MWh`

      - `zipcodes`: `pd.DataFrame` of the OpenEI ZIP code look-up with
        columns `zip` (5-digit text), `utility_id`, `state`
    """

    CACHE_VERSION = 1
    """@private Cache schema version"""

    URLS = [
        "https://services3.arcgis.com/OYP7N6mAJJCyH6hd/arcgis/rest/services/"
            "Electric_Retail_Service_Territories_HIFLD/FeatureServer/0/query",
        "https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/energy/MapServer/26/query",
        ]
    """ArcGIS REST query endpoints of the HIFLD retail service territory layer:
    the NBAM public copy of the final HIFLD Open release (2,931 territories,
    validated 2024-09-26), then the NASA NCCS mirror"""

    ZIP_SUBMISSIONS = {2018:449,2019:4042,2020:5650,2021:5806,2022:5993,2023:6225,
        2024:8563,2025:10259}
    """OpenEI submissions of "U.S. Electric Utility Companies and Rates:
    Look-up by Zip Code" by year (CC BY 4.0)"""

    ZIP_FILES = {
        "default": ["iou_zipcodes_{year}.csv","non_iou_zipcodes_{year}.csv"],
        2018: ["iouzipcodes2018.csv","noniouzipcodes2018.csv"],
        2019: ["iou_zipcodes_2019.csv","non_iou_zipcodes_2019.csv"],
        }
    """File names of the ZIP code look-up in each submission"""

    PAGE_SIZE = 1000
    """Features requested per page"""

    MIN_FEATURES = 2000
    """Fewest features accepted from an endpoint (the national layer has
    about 2,900; smaller layers are regional copies and are skipped)"""

    SIMPLIFY = 0.001
    """Geometry simplification tolerance requested from the server (degrees)"""

    COUNTIES = "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip"
    """Census cartographic county boundaries"""

    def __init__(self, # pylint: disable=too-many-arguments
            year:int,
            *,
            polygons:pd.DataFrame|None=None,
            counties:pd.DataFrame|None=None,
            listed:pd.DataFrame|None=None,
            sales:pd.DataFrame|None=None,
            zipcodes:pd.DataFrame|None=None,
            refresh:bool=False):
        """Construct the lookup

        Arguments
        ---------

          - `year`: year of the EIA-861 tables used

          - `polygons`, `counties`, `listed`, `sales`, `zipcodes`: data to use
            instead of downloading it (see the class attributes for the
            columns)

          - `refresh`: download the data again (default `False`)

        Raises
        ------

          - `RuntimeError`: a source cannot be downloaded
        """
        self.year = year
        if polygons is None:
            try:
                polygons = self.territories(refresh)
            except RuntimeError as err:
                _logger.warning(f"service territory polygons not available ({err}); "
                    "utilities are assigned from EIA-861 county listings only")
                polygons = pd.DataFrame(columns=["utility_id","name","geometry"])
        self.polygons = polygons
        self.counties = self.county_shapes(refresh) if counties is None else counties
        self.listed = eia_counties(year) if listed is None else listed
        self.sales = eia_sales(year) if sales is None else sales
        if zipcodes is None:
            try:
                zipcodes = self.zip_lookup(year,refresh)
            except RuntimeError as err:
                _logger.warning(f"ZIP code look-up not available ({err}); not used")
                zipcodes = pd.DataFrame(columns=["zip","utility_id","state"])
        self.zipcodes = zipcodes
        self._zip_index = zipcodes.groupby("zip")["utility_id"] \
            .apply(lambda x: sorted(set(x))).to_dict()
        self._tree = STRtree(list(self.polygons["geometry"]))
        self._county_index = dict(zip(self.counties["fips"],self.counties["geometry"]))
        self._names = dict(zip(self.polygons["utility_id"],self.polygons["name"]))
        self._county_tree = STRtree(list(self.counties["geometry"]))

    def locate(self,latitude:float,longitude:float) -> list[int]:
        """Utilities whose territory contains a point (sorted by id)"""
        point = Point(longitude,latitude)
        found = self._tree.query(point,predicate="intersects")
        return sorted(set(int(x) for x in self.polygons["utility_id"].iloc[found]
            if pd.notna(x)))

    def county_of(self,latitude:float,longitude:float) -> str:
        """County FIPS code containing a point (`""` if none)"""
        found = self._county_tree.query(Point(longitude,latitude),predicate="intersects")
        return str(self.counties["fips"].iloc[found[0]]) if len(found) else ""

    def county(self,fips:str) -> pd.Series:
        """EIA-861 utilities of a county with the share of its area their
        territory covers (descending)"""
        ids = sorted(set(self.listed.loc[self.listed["fips"] == fips,"utility_id"]))
        area = self._county_index.get(fips)
        shares = {}
        for utility in ids:
            share = 0.0
            if area is not None and area.area > 0:
                geometry = self.polygons.loc[self.polygons["utility_id"] == utility,"geometry"]
                share = sum(overlap_area(area,x) for x in geometry)/area.area
            shares[utility] = share
        return pd.Series(shares,dtype=float).sort_values(ascending=False,kind="stable")

    def assign(self,state:str,fips:str="",
            latitude:float|None=None,longitude:float|None=None,zipcode:str="") -> dict:
        """Choose the utility and BA for a facility

        Returns
        -------

          - `dict`: `utility_id` (`Int64` NA if none), `utility`,
            `territory_overlap`, `territory_utilities`, `ba`, `utility_method`
            (`point`, `zip`, `county`, or `none`)
        """
        candidates,method,shares = [],"none",None
        if latitude is not None and longitude is not None \
                and pd.notna(latitude) and pd.notna(longitude):
            candidates = self.locate(latitude,longitude)
            method = "point" if candidates else method
        code = str(zipcode or "").strip()[:5]
        if not candidates and len(code) == 5 and code in self._zip_index:
            candidates = list(self._zip_index[code])
            method = "zip"
        if not candidates and fips:
            shares = self.county(fips)
            candidates = list(shares.index)
            method = "county" if candidates else method
        if not candidates:
            return {"utility_id":pd.NA,"utility":"","territory_overlap":False,
                "territory_utilities":"","ba":"","utility_method":"none"}
        chosen = self.choose(candidates,state,shares)
        names = [self.name(x) for x in sorted(candidates)]
        return {
            "utility_id": chosen,
            "utility": self.name(chosen),
            "territory_overlap": len(candidates) > 1,
            "territory_utilities": "|".join(names),
            "ba": self.ba(chosen,state),
            "utility_method": method,
            }

    def choose(self,candidates:list[int],state:str,shares:pd.Series|None=None) -> int:
        """Decision 11b tie rule (see the module documentation)"""
        if len(candidates) == 1:
            return candidates[0]
        sales = self.sales[(self.sales["state"] == state)
            & self.sales["utility_id"].isin(candidates)]
        serving = set(sales.loc[sales["service"].isin(["Bundled","Delivery"]),"utility_id"])
        pool = [x for x in candidates if x in serving] or list(candidates)
        industrial = sales.groupby("utility_id")["ind_MWh"].sum()
        def key(utility):
            share = shares.get(utility,0.0) if shares is not None else 0.0
            return (-share,-industrial.get(utility,0.0),utility)
        return sorted(pool,key=key)[0]

    def name(self,utility:int) -> str:
        """Utility name (HIFLD, else EIA-861)"""
        if utility in self._names and self._names[utility]:
            return str(self._names[utility])
        found = self.sales.loc[self.sales["utility_id"] == utility,"utility_name"] \
            if "utility_name" in self.sales else pd.Series(dtype=str)
        return str(found.iloc[0]) if len(found) else ""

    def ba(self,utility:int,state:str) -> str:
        """Decision 12: BA with the most retail sales for the utility in the state"""
        rows = self.sales[(self.sales["utility_id"] == utility) & (self.sales["state"] == state)
            & (self.sales["ba"] != "")]
        if rows.empty:
            rows = self.sales[(self.sales["utility_id"] == utility) & (self.sales["ba"] != "")]
        if rows.empty:
            return ""
        return str(rows.groupby("ba")["tot_MWh"].sum().idxmax())

    @classmethod
    def territories(cls,refresh:bool=False) -> pd.DataFrame:
        """HIFLD retail service territory polygons (cached as gzipped GeoJSON)"""
        cache = cache_entry("territories.geojson.gz",version=cls.CACHE_VERSION)
        if refresh or not cache.exists():
            features,errors = None,[]
            for url in cls.URLS:
                try:
                    found = cls._query(url)
                except RuntimeError as err:
                    errors.append(str(err))
                    continue
                if len(found) >= cls.MIN_FEATURES:
                    features = found
                    _logger.debug(f"{len(found)} territories from {url}")
                    break
                errors.append(f"{url} returned only {len(found)} features")
            if features is None:
                raise RuntimeError(f"HIFLD territories not available: {errors}")
            with gzip.open(cache.pathname,"wt",encoding="utf-8") as fh:
                json.dump({"type":"FeatureCollection","features":features},fh)
        with gzip.open(cache.pathname,"rt",encoding="utf-8") as fh:
            collection = json.load(fh)
        return parse_features(collection["features"])

    @classmethod
    def _query(cls,url:str) -> list:
        """@private Page through an ArcGIS REST query endpoint as GeoJSON"""
        features,offset = [],0
        while True:
            content = download(url,params={"where":"1=1","outFields":"*","outSR":4326,
                "f":"geojson","resultOffset":offset,"resultRecordCount":cls.PAGE_SIZE,
                "maxAllowableOffset":cls.SIMPLIFY,"geometryPrecision":5},timeout=600)
            page = json.loads(content)
            if "features" not in page:
                raise RuntimeError(f"{url} returned no features ({str(page)[:200]})")
            features.extend(page["features"])
            more = page.get("exceededTransferLimit") \
                or (page.get("properties") or {}).get("exceededTransferLimit")
            if not page["features"] or (len(page["features"]) < cls.PAGE_SIZE and not more):
                break
            offset += len(page["features"])
        if not features:
            raise RuntimeError(f"{url} returned no features")
        return features

    @classmethod
    def zip_lookup(cls,year:int,refresh:bool=False) -> pd.DataFrame:
        """OpenEI ZIP code to EIA utility look-up for the latest year at or
        before `year` (cached)"""
        years = [y for y in sorted(cls.ZIP_SUBMISSIONS,reverse=True) if y <= year] \
            or [min(cls.ZIP_SUBMISSIONS)]
        zip_year = years[0]
        cache = cache_entry("zipcodes",f"{zip_year}.csv.gz",version=cls.CACHE_VERSION)
        if refresh or not cache.exists():
            frames = []
            names = cls.ZIP_FILES.get(zip_year,cls.ZIP_FILES["default"])
            for name in names:
                url = f"https://data.openei.org/files/{cls.ZIP_SUBMISSIONS[zip_year]}/" \
                    + name.format(year=zip_year)
                frames.append(pd.read_csv(io.BytesIO(download(url)),dtype=str))
            data = pd.concat(frames,ignore_index=True)
            data.columns = [x.strip().lower() for x in data.columns]
            data = pd.DataFrame({"zip":data["zip"].str.strip().str.zfill(5),
                "utility_id":pd.to_numeric(data["eiaid"],errors="coerce"),
                "state":data["state"].str.strip()}).dropna(subset=["utility_id"])
            data["utility_id"] = data["utility_id"].astype(int)
            data.drop_duplicates().to_csv(cache.pathname,index=False,compression="gzip")
        return pd.read_csv(cache.pathname,dtype={"zip":str,"state":str})

    @classmethod
    def county_shapes(cls,refresh:bool=False) -> pd.DataFrame:
        """Census cartographic county boundaries"""
        cache = cache_entry("counties.zip",version=cls.CACHE_VERSION)
        if refresh or not cache.exists():
            download(cls.COUNTIES,stream_to=cache.pathname)
        with zipfile.ZipFile(cache.pathname) as fh:
            stem = next(x[:-4] for x in fh.namelist() if x.endswith(".shp"))
            reader = shapefile.Reader(shp=io.BytesIO(fh.read(stem+".shp")),
                shx=io.BytesIO(fh.read(stem+".shx")),dbf=io.BytesIO(fh.read(stem+".dbf")))
            fields = [x[0] for x in reader.fields[1:]]
            rows = []
            for record,geometry in zip(reader.records(),reader.shapes()):
                values = dict(zip(fields,record))
                rows.append({"fips":str(values["GEOID"]),
                    "geometry":make_shape(geometry.__geo_interface__)})
        return pd.DataFrame(rows)

def overlap_area(area,geometry) -> float:
    """@private Area of the intersection of two geometries

    GEOS rejects some invalid polygons (e.g., self-intersecting rings) with a
    `TopologyException`; both geometries are then repaired with
    `shapely.make_valid()` and the intersection is computed again.
    """
    try:
        return area.intersection(geometry).area
    except GEOSException as err:
        _logger.debug(f"repairing invalid geometry ({err})")
        return make_valid(area).intersection(make_valid(geometry)).area

def parse_features(features:list) -> pd.DataFrame:
    """@private Territory polygons from GeoJSON features (`ID`, `NAME` in any case)"""
    rows = []
    for feature in features:
        properties = {str(k).upper():v for k,v in (feature.get("properties") or {}).items()}
        geometry = feature.get("geometry")
        if not geometry:
            continue
        utility = pd.to_numeric(properties.get("ID"),errors="coerce")
        if pd.isna(utility):
            continue
        rows.append({"utility_id":int(utility),"name":str(properties.get("NAME") or "").strip(),
            "geometry":make_shape(geometry)})
    return pd.DataFrame(rows,columns=["utility_id","name","geometry"])

def eia_counties(year:int) -> pd.DataFrame:
    """@private EIA-861 utility counties as `utility_id`, `state`, `fips`"""
    from eia import Form861Territory # pylint: disable=import-outside-toplevel
    from fips import Counties # pylint: disable=import-outside-toplevel
    data = latest(Form861Territory,year).reset_index()
    counties = Counties()
    key = {(st,normalize_county(c)):f
        for st,c,f in zip(counties["ST"],counties["COUNTY"],counties["FIPS"])}
    data["fips"] = [key.get((s,normalize_county(c)),"")
        for s,c in zip(data["state"],data["county"])]
    return data.rename(columns={"utility":"utility_id"})[["utility_id","state","fips"]]

def eia_sales(year:int) -> pd.DataFrame:
    """@private EIA-861 sales as `utility_id`, `utility_name`, `state`, `ba`,
    `service`, `ind_MWh`, `tot_MWh` (adjustment and withheld rows dropped)"""
    from eia import Form861Sales # pylint: disable=import-outside-toplevel
    data = latest(Form861Sales,year).reset_index()
    data = data[~data["utility"].isin([88888,99999])]
    return pd.DataFrame({"utility_id":data["utility"],"utility_name":data["utility_name"],
        "state":data["state"],"ba":data["ba"],"service":data["service"],
        "ind_MWh":data["ind_energy_mwh"].fillna(0),"tot_MWh":data["tot_energy_mwh"].fillna(0)})

def latest(form,year:int) -> pd.DataFrame:
    """@private Annual EIA form for the latest published year at or before `year`"""
    error = None
    for form_year in range(year,2015,-1):
        try:
            return form(form_year)
        except (RuntimeError,ValueError) as err:
            error = err
    raise RuntimeError(f"no {form.__name__} for {year=} or earlier ({error})")

SUFFIXES = (" county"," parish"," city and borough"," borough"," census area",
    " municipality"," municipio")
"""@private County name suffixes removed when matching names (" city" is kept:
Baltimore and Baltimore City are different counties)"""

def normalize_county(name:str) -> str:
    """@private Normalize a county name for matching (lower case, no suffix or punctuation)"""
    text = str(name).lower().replace(".","").replace("'","").replace("-"," ").strip()
    text = text.replace("saint ","st ")
    for suffix in SUFFIXES:
        if text.endswith(suffix) and text != suffix.strip():
            text = text[:-len(suffix)]
            break
    return " ".join(text.split())
