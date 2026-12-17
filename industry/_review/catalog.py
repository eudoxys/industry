"""Review the industrial load catalog by state, county, and year

Run with

    marimo run industry/_review/catalog.py

or, to open with a catalog already built,

    marimo run industry/_review/catalog.py -- --year 2022 --state DE

See `industry/_review/README.md`.
"""

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium",app_title="Industrial load catalog review")


@app.cell(hide_code=True)
def _():
    import datetime as dt
    import marimo as mo
    import pandas as pd
    import altair as alt
    from fips import Counties
    import industry
    import shapely
    from shapely.geometry import MultiPolygon, Polygon, mapping
    from shapely.geometry.polygon import orient
    from industry.loadshape import LoadShape, hours
    from industry.territory import Territory
    from industry._naics import sector
    _ = alt.data_transformers.disable_max_rows()
    return (Counties, LoadShape, MultiPolygon, Polygon, Territory, alt, dt, hours, industry,
        mapping, mo, orient, pd, sector, shapely)


@app.cell(hide_code=True)
def _(industry, mo):
    mo.md(f"""
    # Industrial load catalog review

    View the `industry` catalog of US industrial and agricultural loads with
    nameplate above 1 MW by state, county, and year (`industry` version
    {industry.__version__}).

    **Every load value is a model estimate, not a measurement.** Synthetic
    facilities (`basis` = `synthetic`) stand for Census CBP establishments
    and have no name or coordinates. Building a state for the first time
    downloads the source data (the FRS national file alone is 360 MB);
    later builds read the cache.
    """)
    return


@app.cell(hide_code=True)
def _(Counties, dt, mo):
    COLOR = "#257de0"
    SECTORS = {"manufacturing":"#257de0","mining":"#f47230","agriculture":"#00b894",
        "warehousing":"#f2a600","water":"#ee7fac"}
    YEARS = list(range(2018,dt.date.today().year))
    STATES = sorted(Counties()["ST"].unique())
    args = mo.cli_args()
    default_year = int(args.get("year",2022))
    default_state = str(args.get("state","DE")).upper()
    controls = mo.ui.batch(
        mo.md("{year} {state} {utilities}"),
        {
            "year": mo.ui.dropdown([str(x) for x in YEARS],value=str(default_year),label="Year"),
            "state": mo.ui.dropdown(STATES,value=default_state,label="State"),
            "utilities": mo.ui.switch(value=True,label="Assign utility and BA"),
        }).form(submit_button_label="Build catalog",bordered=False)
    controls
    return COLOR, SECTORS, YEARS, args, controls, default_state, default_year


@app.cell(hide_code=True)
def _(industry):
    _catalogs = {}

    def build(year:int,state:str,utilities:bool,bar=None):
        """Catalog of one state and year, cached for the session

        `bar` is a marimo progress bar; the build advances it by 100 steps,
        using the fraction of the build that `industry.Catalog` reports to
        its `progress` callback, with each progress message as the subtitle.
        """
        key = (year,state,utilities)
        done = [0]

        def progress(message,fraction=None):
            step = 0 if fraction is None else max(0,round(100*fraction)-done[0])
            done[0] += step
            if bar is not None:
                bar.update(increment=step,subtitle=message)

        if key in _catalogs:
            progress(f"{year} {state} catalog already built",1.0)
        else:
            _catalogs[key] = industry.Catalog(year,states=state,utilities=utilities,
                progress=progress)
            progress(f"{year} {state} catalog built",1.0)
        return _catalogs[key]
    return (build,)


@app.cell(hide_code=True)
def _(args, controls, default_state, default_year, mo):
    if controls.value is not None:
        selection = {"year":int(controls.value["year"]),"state":controls.value["state"],
            "utilities":bool(controls.value["utilities"])}
    elif "year" in args:
        selection = {"year":default_year,"state":default_state,
            "utilities":str(args.get("utilities","true")).lower() != "false"}
    else:
        selection = None
    mo.stop(selection is None,mo.md("Choose a year and a state, then press **Build catalog**."))
    return (selection,)


@app.cell(hide_code=True)
def _(build, mo, selection):
    with mo.status.progress_bar(total=100,
            title=f"Building the {selection['year']} catalog for {selection['state']}",
            remove_on_exit=True) as _bar:
        try:
            catalog = build(selection["year"],selection["state"],selection["utilities"],_bar)
            error = None
        except Exception as err: # pylint: disable=broad-exception-caught
            catalog = None
            error = err
    mo.stop(catalog is None,mo.callout(mo.md(f"Catalog build failed: `{error}`"),kind="danger"))
    return (catalog,)


@app.cell(hide_code=True)
def _(catalog, mo):
    _counties = (catalog[["fips","county"]].drop_duplicates().sort_values("county"))
    county_options = {"All counties":None}
    county_options.update({f"{name} ({fips})":fips for fips,name in
        zip(_counties["fips"],_counties["county"].fillna(""))})
    county = mo.ui.dropdown(county_options,value="All counties",label="County")
    agriculture = mo.ui.switch(value=False,label="Include agriculture (NAICS 11)")
    mo.hstack([county,agriculture],justify="start",gap=2)
    return agriculture, county


@app.cell(hide_code=True)
def _(agriculture, catalog, county):
    def subset(data):
        """Rows of the chosen county, without agriculture unless it is included"""
        if county.value is not None:
            data = data[data["fips"] == county.value]
        if not agriculture.value:
            data = data[~data["agricultural"].astype(bool)]
        return data

    view = subset(catalog)
    place = county.selected_key if county.value is not None else "all counties"
    if agriculture.value:
        place += ", with agriculture"
    return place, subset, view


@app.cell(hide_code=True)
def _(Counties, MultiPolygon, Polygon, Territory, mapping, orient, shapely):
    _borders = {}
    _names = Counties()
    _fips_of = {state:set(_names.loc[_names["ST"] == state,"FIPS"]) for state in _names["ST"].unique()}
    _name_of = dict(zip(_names["FIPS"],_names["COUNTY"]))

    def _feature(geometry,properties):
        """GeoJSON feature with exterior rings clockwise, as Vega's projections expect"""
        geometry = geometry.simplify(0.002,preserve_topology=True)
        parts = list(geometry.geoms) if hasattr(geometry,"geoms") else [geometry]
        parts = [orient(x,sign=-1.0) for x in parts if isinstance(x,Polygon) and not x.is_empty]
        if not parts:
            return None
        shape = parts[0] if len(parts) == 1 else MultiPolygon(parts)
        return {"type":"Feature","geometry":mapping(shape),"properties":properties}

    def borders(state:str):
        """County and state border features of a state (Census cartographic
        boundaries, as cached by `industry.Territory`), kept for the session"""
        if state not in _borders:
            if "_all" not in _borders:
                _borders["_all"] = Territory.county_shapes()
            shapes = _borders["_all"]
            shapes = shapes[shapes["fips"].isin(_fips_of.get(state,set()))]
            counties = [_feature(g,{"fips":f,"county":_name_of.get(f,f)})
                for f,g in zip(shapes["fips"],shapes["geometry"])]
            outline = _feature(shapely.union_all(list(shapes["geometry"])),{"state":state}) \
                if len(shapes) else None
            _borders[state] = ([x for x in counties if x],[outline] if outline else [])
        return _borders[state]
    return (borders,)


@app.cell(hide_code=True)
def _(COLOR, alt, borders, county, mo, selection, view):
    try:
        _counties,_state = borders(selection["state"])
        _note = ""
    except Exception as err: # pylint: disable=broad-exception-caught
        _counties,_state = [],[]
        _note = f" County and state borders are not available ({err})."
    _layers = []
    if _counties:
        _layers.append(alt.Chart(alt.Data(values=_counties)).mark_geoshape(
            fill="transparent",stroke="#b4b4b4",strokeWidth=0.6).encode(
            tooltip=[alt.Tooltip("properties.county:N",title="County"),
                alt.Tooltip("properties.fips:N",title="FIPS")]))
        _chosen = [x for x in _counties if x["properties"]["fips"] == county.value]
        if _chosen:
            _layers.append(alt.Chart(alt.Data(values=_chosen)).mark_geoshape(
                fill="#e3edf9",stroke="#5d5d5d",strokeWidth=1.2))
    if _state:
        _layers.append(alt.Chart(alt.Data(values=_state)).mark_geoshape(
            fill="transparent",stroke="#5d5d5d",strokeWidth=1.4))
    _points = view.dropna(subset=["latitude","longitude"])
    if len(_points):
        _layers.append(alt.Chart(_points).mark_circle(color=COLOR,opacity=0.75,stroke="white",
            strokeWidth=1).encode(
            longitude="longitude:Q",latitude="latitude:Q",
            size=alt.Size("average_MW:Q",title="Average MW",scale=alt.Scale(range=[64,900])),
            tooltip=[alt.Tooltip("name:N",title="Name"),alt.Tooltip("naics:N",title="NAICS"),
                alt.Tooltip("county:N",title="County"),
                alt.Tooltip("average_MW:Q",title="Average MW",format=",.1f"),
                alt.Tooltip("peak_MW:Q",title="Peak MW",format=",.1f"),
                alt.Tooltip("utility:N",title="Utility"),alt.Tooltip("ba:N",title="BA")]))
    if _layers:
        map_view = mo.vstack([
            alt.layer(*_layers).project(type="albersUsa").properties(
                title="Facility locations",width="container",height=420),
            mo.md(f"Facilities without coordinates (not shown): {len(view)-len(_points):,}.{_note}")])
    else:
        map_view = mo.md(f"No facilities with coordinates.{_note}")
    return (map_view,)


@app.cell(hide_code=True)
def _(Counties, LoadShape, hours, industry, pd, sector):
    _shapes = {}
    _qpc = {}
    _tz = dict(zip(Counties()["FIPS"],Counties()["TZOFFSET"]))

    def hourly(data,year:int) -> pd.DataFrame:
        """Hourly modeled load (MW) by sector, in local standard time (hour-beginning)

        Sums `average_MW` times the facility's NAICS load shape, as the
        catalog builds it (`industry.loadshape.LoadShape`, time zone from the
        county, default UTC-6). Row `i` is local standard hour `i` of the
        year in each facility's own time zone.
        """
        index = pd.date_range(f"{year}-01-01",periods=len(hours(year)),freq="h",name="time")
        result = pd.DataFrame(index=index)
        if data.empty:
            return result
        groups = data.assign(offset=data["fips"].map(_tz).fillna(-6.0).astype(float),
            sector=data["naics"].map(sector).replace("","other")) \
            .groupby(["naics","offset","sector"])["average_MW"].sum()
        for (naics,offset,name),average in groups.items():
            key = (naics,offset,year)
            if key not in _shapes:
                if sector(naics) == "manufacturing" and year not in _qpc:
                    _qpc[year] = industry.QPC(year)
                _shapes[key] = LoadShape(naics,year,tzoffset=offset,qpc=_qpc.get(year)).to_numpy()
            values = average*_shapes[key]
            result[name] = result[name]+values if name in result else values
        return result
    return (hourly,)


@app.cell(hide_code=True)
def _(mo):
    by_sector = mo.ui.switch(value=False,label="By sector")
    get_tab,set_tab = mo.state("By NAICS")
    return by_sector, get_tab, set_tab


@app.cell(hide_code=True)
def _(COLOR, SECTORS, alt, by_sector, hourly, mo, pd, selection, view):
    try:
        _load = hourly(view,selection["year"])
        _error = None
    except Exception as err: # pylint: disable=broad-exception-caught
        _load,_error = None,err
    if _error is not None:
        hourly_view = mo.callout(mo.md(f"Hourly load not available: `{_error}`"),kind="warn")
    elif _load.empty or _load.shape[1] == 0:
        hourly_view = mo.md("No facilities.")
    else:
        _total = _load.sum(axis=1)
        _names = ([x for x in SECTORS if x in _load.columns]
            +[x for x in _load.columns if x not in SECTORS]) if by_sector.value else ["total"]
        # one compact table for every layer: local time text and rounded MW
        _data = (_load[_names] if by_sector.value else pd.DataFrame({"total":_total})).round(2)
        if by_sector.value:
            _data["total"] = _total.round(2)
        _data.insert(0,"time",_load.index.strftime("%Y-%m-%dT%H:%M"))
        _data = _data.reset_index(drop=True)
        _brush = alt.selection_interval(encodings=["x"],name="window")
        _hover = alt.selection_point(nearest=True,on="pointerover",encodings=["x"],
            empty=False,clear="pointerout",name="hover")
        if by_sector.value:
            _others = [x for x in _names if x not in SECTORS]
            _color = alt.Color("series:N",title=None,sort=_names,
                legend=alt.Legend(orient="top",direction="horizontal",symbolType="stroke"),
                scale=alt.Scale(domain=_names,range=[SECTORS[x] for x in _names if x in SECTORS]
                    +["#6a4ce2","#ec4647"][:len(_others)]))
        else:
            _color = alt.value(COLOR)
        _base = alt.Chart(_data)
        _x = alt.X("time:T",title=None,scale=alt.Scale(domain=_brush))
        _lines = _base.transform_fold(_names,as_=["series","MW"]).mark_line(strokeWidth=1.25,
            interpolate="step-after",clip=True).encode(
            x=_x,y=alt.Y("MW:Q",title="Load (MW)"),color=_color)
        _tips = [alt.Tooltip("time:T",title="Local standard time",format="%a %b %-d %Y, %H:00")]+[
            alt.Tooltip(f"{x}:Q",title=f"{x} (MW)",format=",.1f")
            for x in (_names+["total"] if by_sector.value else _names)]
        _rule = _base.mark_rule(color="#7a7a7a",strokeWidth=1,clip=True).encode(
            x=_x,opacity=alt.condition(_hover,alt.value(1),alt.value(0)),tooltip=_tips
            ).add_params(_hover)
        _detail = alt.layer(_lines,_rule).properties(width="container",height=300,
            title="Hourly modeled load (drag on the overview below to zoom)")
        _overview = _base.mark_area(color=COLOR,opacity=0.35,interpolate="step-after").encode(
            x=alt.X("time:T",title="Local standard time, hour-beginning"),
            y=alt.Y("total:Q",title="Total MW",axis=alt.Axis(tickCount=2))
            ).add_params(_brush).properties(width="container",height=70)
        _wide = _data
        _nhours = len(_total)
        hourly_view = mo.vstack([
            by_sector,
            alt.vconcat(_detail,_overview).resolve_scale(color="independent"),
            mo.md(f"Mean {_total.mean():,.1f} MW (catalog average {view['average_MW'].sum():,.1f} MW), "
                f"peak {_total.max():,.1f} MW at {_total.idxmax():%b %-d %H:00}, minimum "
                f"{_total.min():,.1f} MW, energy {_total.sum()/1000:,.0f} GWh over {_nhours:,} hours. "
                "Each facility's shape is in its own local standard time; non-manufacturing "
                "shapes are flat (`industry.loadshape`)."),
            mo.download(_wide.to_csv(index=False).encode(),
                filename=f"industry_hourly_{selection['state']}_{selection['year']}.csv",
                mimetype="text/csv",label="Download hourly load as CSV"),
        ])
    return (hourly_view,)


@app.cell(hide_code=True)
def _(COLOR, alt, get_tab, hourly_view, map_view, mo, pd, sector, set_tab, view):
    _data = view.assign(subsector=view["naics"].str[:3],sector=view["naics"].map(sector))
    _data = _data.groupby(["subsector","sector"],as_index=False).agg(
        facilities=("facility_id","count"),average_MW=("average_MW","sum"),
        nameplate_MW=("nameplate_MW","sum")).sort_values("average_MW",ascending=False)
    _bars = alt.Chart(_data).mark_bar(color=COLOR,cornerRadiusEnd=4,size=12).encode(
        x=alt.X("average_MW:Q",title="Average load (MW)"),
        y=alt.Y("subsector:N",sort="-x",title="NAICS subsector"),
        tooltip=[alt.Tooltip("subsector:N",title="NAICS"),alt.Tooltip("sector:N",title="Sector"),
            alt.Tooltip("facilities:Q",title="Facilities"),
            alt.Tooltip("average_MW:Q",title="Average MW",format=",.1f"),
            alt.Tooltip("nameplate_MW:Q",title="Nameplate MW",format=",.1f")],
        ).properties(title="Average load by NAICS subsector",width="container",
            height=max(120,22*len(_data)))
    _peaks = alt.Chart(pd.DataFrame(view)).mark_bar(color=COLOR,cornerRadiusEnd=4).encode(
        x=alt.X("peak_hour:O",title="Hour of peak (local standard time, hour-beginning)"),
        y=alt.Y("count():Q",title="Facilities"),
        tooltip=[alt.Tooltip("peak_hour:O",title="Hour"),alt.Tooltip("count():Q",title="Facilities")],
        ).properties(title="Hour of facility peak load",width="container",height=240)
    mo.ui.tabs({
        "By NAICS": mo.ui.altair_chart(_bars,chart_selection=False,legend_selection=False)
            if len(_data) else mo.md("No facilities."),
        "Map": map_view,
        "Hourly load": hourly_view,
        "Peak hours": mo.ui.altair_chart(_peaks,chart_selection=False,legend_selection=False)
            if len(view) else mo.md("No facilities."),
    },value=get_tab(),on_change=set_tab)
    return


@app.cell(hide_code=True)
def _(agriculture, county, mo, selection, view):
    _columns = ["facility_id","name","naics","county","fips","basis","nameplate_MW","average_MW",
        "peak_MW","peak_doy","peak_hour","minimum_MW","utility","ba","sources"]
    _name = (f"industry_{selection['state']}_{county.value or 'all'}_{selection['year']}"
        f"{'_with_agriculture' if agriculture.value else ''}.csv")
    mo.vstack([
        mo.md("### Facilities"),
        mo.ui.table(view[_columns].sort_values("average_MW",ascending=False).reset_index(drop=True)
            .round({"nameplate_MW":2,"average_MW":2,"peak_MW":2,"minimum_MW":2}),
            page_size=20,selection=None),
        mo.download(view.to_csv(index=False).encode(),filename=_name,mimetype="text/csv",
            label="Download all columns as CSV"),
    ])
    return


@app.cell(hide_code=True)
def _(YEARS, mo, selection):
    compare = mo.ui.multiselect([str(x) for x in YEARS],value=[str(selection["year"])],
        label="Years").form(submit_button_label="Compare years",bordered=False)
    mo.vstack([
        mo.md(f"""
    ### Compare years

    Builds the catalog of {selection['state']} for each chosen year (a few
    minutes per year on a first build) and keeps the county and agriculture
    choices above.
    """),
        compare])
    return (compare,)


@app.cell(hide_code=True)
def _(COLOR, alt, build, compare, hours, mo, pd, place, selection, subset):
    mo.stop(compare.value is None or len(compare.value) == 0)
    _rows = []
    _list = sorted(int(x) for x in compare.value)
    with mo.status.progress_bar(total=100*len(_list),title="Building catalogs",
            remove_on_exit=True) as _bar:
        _built = {}
        for _n,_year in enumerate(_list):
            _bar.update(increment=0,title=f"Building the {_year} catalog for {selection['state']} "
                f"({_n+1} of {len(_list)})")
            _built[_year] = build(_year,selection["state"],selection["utilities"],_bar)
    for _year,_data in _built.items():
        _data = subset(_data)
        _rows.append({"year":str(_year),"facilities":len(_data),
            "named":int((_data["basis"] != "synthetic").sum()),
            "nameplate_MW":_data["nameplate_MW"].sum(),"average_MW":_data["average_MW"].sum(),
            "energy_GWh":_data["average_MW"].sum()*len(hours(_year))/1000})
    _years = pd.DataFrame(_rows)

    def _chart(column,title):
        _axis = alt.Axis(format="d",tickMinStep=1) if column == "facilities" else alt.Axis()
        return mo.ui.altair_chart(alt.Chart(_years).mark_bar(color=COLOR,cornerRadiusEnd=4,size=24).encode(
            x=alt.X("year:O",title="Year",axis=alt.Axis(labelAngle=0)),y=alt.Y(f"{column}:Q",title=title,axis=_axis),
            tooltip=[alt.Tooltip("year:O",title="Year"),alt.Tooltip(f"{column}:Q",title=title,format=",.0f")],
            ).properties(title=title,width="container",height=220),
            chart_selection=False,legend_selection=False)

    mo.vstack([
        mo.md(f"#### {selection['state']}, {place}"),
        mo.hstack([_chart("facilities","Facilities"),_chart("average_MW","Average load (MW)"),
            _chart("energy_GWh","Annual energy (GWh)")],widths="equal"),
        mo.ui.table(_years.round(1),selection=None),
    ])
    return


if __name__ == "__main__":
    app.run()
