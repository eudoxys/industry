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
    from industry.loadshape import hours
    from industry._naics import sector
    return Counties, alt, dt, hours, industry, mo, pd, sector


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
    return COLOR, YEARS, args, controls, default_state, default_year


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
    county
    return (county,)


@app.cell(hide_code=True)
def _(catalog, county):
    view = catalog if county.value is None else catalog[catalog["fips"] == county.value]
    place = county.selected_key if county.value is not None else "all counties"
    return place, view


@app.cell(hide_code=True)
def _(hours, mo, place, selection, view):
    _nhours = len(hours(selection["year"]))
    _synthetic = int((view["basis"] == "synthetic").sum())
    mo.vstack([
        mo.md(f"## {selection['state']}, {place}, {selection['year']}"),
        mo.hstack([
            mo.stat(f"{len(view):,}",label="Facilities",
                caption=f"{len(view)-_synthetic:,} named, {_synthetic:,} synthetic"),
            mo.stat(f"{view['nameplate_MW'].sum():,.0f} MW",label="Nameplate"),
            mo.stat(f"{view['average_MW'].sum():,.0f} MW",label="Average load"),
            mo.stat(f"{view['peak_MW'].sum():,.0f} MW",label="Sum of facility peaks",
                caption="non-coincident"),
            mo.stat(f"{view['average_MW'].sum()*_nhours/1000:,.0f} GWh",label="Annual energy"),
        ],widths="equal"),
    ])
    return


@app.cell(hide_code=True)
def _(COLOR, alt, mo, pd, sector, view):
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

    _points = view.dropna(subset=["latitude","longitude"])
    _missing = len(view)-len(_points)
    if len(_points) > 0:
        _map = alt.Chart(_points).mark_circle(color=COLOR,opacity=0.7,stroke="white",
            strokeWidth=1).encode(
            longitude="longitude:Q",latitude="latitude:Q",
            size=alt.Size("average_MW:Q",title="Average MW",scale=alt.Scale(range=[64,900])),
            tooltip=[alt.Tooltip("name:N",title="Name"),alt.Tooltip("naics:N",title="NAICS"),
                alt.Tooltip("county:N",title="County"),
                alt.Tooltip("average_MW:Q",title="Average MW",format=",.1f"),
                alt.Tooltip("peak_MW:Q",title="Peak MW",format=",.1f"),
                alt.Tooltip("utility:N",title="Utility"),alt.Tooltip("ba:N",title="BA")],
            ).project(type="mercator").properties(title="Facility locations",
                width="container",height=360)
        _map_view = mo.vstack([mo.ui.altair_chart(_map,chart_selection=False,legend_selection=False),
            mo.md(f"Facilities without coordinates (not shown): {_missing:,}")])
    else:
        _map_view = mo.md("No facilities with coordinates.")

    mo.ui.tabs({
        "By NAICS": mo.ui.altair_chart(_bars,chart_selection=False,legend_selection=False)
            if len(_data) else mo.md("No facilities."),
        "Map": _map_view,
        "Peak hours": mo.ui.altair_chart(alt.Chart(pd.DataFrame(view)).mark_bar(
            color=COLOR,cornerRadiusEnd=4).encode(
            x=alt.X("peak_hour:O",title="Hour of peak (local standard time, hour-beginning)"),
            y=alt.Y("count():Q",title="Facilities"),
            tooltip=[alt.Tooltip("peak_hour:O",title="Hour"),alt.Tooltip("count():Q",title="Facilities")],
            ).properties(title="Hour of facility peak load",width="container",height=240),
            chart_selection=False,legend_selection=False) if len(view) else mo.md("No facilities."),
    })
    return


@app.cell(hide_code=True)
def _(mo, place, selection, view):
    _columns = ["facility_id","name","naics","county","fips","basis","nameplate_MW","average_MW",
        "peak_MW","peak_doy","peak_hour","minimum_MW","utility","ba","sources"]
    _name = f"industry_{selection['state']}_{place.split(' (')[-1].strip(')').replace(' ','_')}_{selection['year']}.csv"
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
    minutes per year on a first build) and keeps the county chosen above.
    """),
        compare])
    return (compare,)


@app.cell(hide_code=True)
def _(COLOR, alt, build, compare, county, hours, mo, pd, place, selection):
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
        if county.value is not None:
            _data = _data[_data["fips"] == county.value]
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
