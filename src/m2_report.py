"""Static M2 figures, one-page findings memo, and a browser reading copy."""

import base64
from html import escape
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.caiso_pipeline import TZ, sha256


def make_figures(root, hourly, tables):
    folder=root/"reports/figures/m2"
    folder.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,"axes.grid":True,"grid.alpha":0.2})
    files=[]
    def save(fig,name):
        target=folder/name
        fig.savefig(target,dpi=160,bbox_inches="tight")
        plt.close(fig)
        files.append(target)
    monthly=tables["monthly_capture"]
    sp=monthly.loc[monthly.hub.eq("SP15")]
    periods=sorted(sp.period.unique())
    x=np.arange(len(periods))
    fig,ax=plt.subplots(figsize=(12,5),layout="constrained")
    for technology,color in [("solar","#d68c00"),("wind","#18856f")]:
        group=sp.loc[sp.technology.eq(technology)].set_index("period").reindex(periods)
        ax.plot(x,group.export_capture_price,"o-",color=color,label=f"{technology.title()} export capture")
    flat=sp.loc[sp.technology.eq("solar")].set_index("period").reindex(periods)
    ax.plot(x,flat.time_weighted_price,"o--",color="#315c9b",label="SP15 time-weighted price")
    ax.axhline(0,color="gray",lw=0.8)
    ax.set_xticks(x,periods,rotation=45,ha="right")
    ax.set_ylabel("$/MWh")
    ax.set_title("2025 monthly capture prices and flat-price benchmark | November capture unavailable")
    ax.legend()
    save(fig,"01_monthly_capture.png")

    hour=hourly.index.tz_convert(TZ).hour
    profiles=hourly.groupby(hour)[["solar_mwh_export","wind_mwh_export","load_mw","SP15"]].mean()
    negative=hourly.SP15.lt(0).groupby(hour).sum()/hourly.SP15.notna().groupby(hour).sum()*100
    fig,axes=plt.subplots(4,1,figsize=(11,10),sharex=True,layout="constrained")
    for technology,color in [("solar","#d68c00"),("wind","#18856f")]:
        axes[0].plot(profiles.index,profiles[f"{technology}_mwh_export"],"o-",color=color,label=technology.title())
    axes[0].set_ylabel("Mean hourly energy\n(MWh per interval)");axes[0].legend();axes[0].set_ylim(bottom=0)
    axes[1].plot(profiles.index,profiles.load_mw,"o-",color="#644397");axes[1].set_ylabel("Mean load (MW)")
    axes[2].plot(profiles.index,profiles.SP15,"o-",color="#315c9b");axes[2].set_ylabel("Mean LMP ($/MWh)");axes[2].axhline(0,color="gray",lw=0.8)
    axes[3].bar(negative.index,negative,color="#bd4545");axes[3].set_ylabel("Negative-price\nobservations (%)");axes[3].set_ylim(0,100)
    axes[3].set_xticks(range(24));axes[3].set_xlabel("Pacific clock hour at delivery interval start")
    fig.suptitle("Observed 2025 hourly profiles | associations, not causal effects")
    save(fig,"02_hourly_profiles_and_load.png")

    days=tables["high_output_days"]
    fig,ax=plt.subplots(figsize=(10,5),layout="constrained")
    points=ax.scatter(days.export_mwh/1000,days.export_capture_price,c=days.mean_load_mw,cmap="viridis",alpha=0.7,s=22)
    ax.axvline(days.solar_output_threshold_mwh.iloc[0]/1000,color="gray",ls="--",label="Observed 75th percentile")
    ax.axhline(0,color="gray",lw=0.8)
    ax.set_xlabel("Solar export proxy (GWh per complete Pacific day)")
    ax.set_ylabel("SP15 solar capture price ($/MWh)")
    ax.set_title("High-output days: retrospective association | November 2 excluded for missing data")
    ax.legend();fig.colorbar(points,ax=ax,label="Mean observed CAISO load (MW)")
    save(fig,"03_high_output_days.png")

    local_month=hourly.index.tz_convert(TZ).strftime("%Y-%m")
    count=hourly.SP15.lt(0).groupby(local_month).sum().reindex(periods)
    fig,axes=plt.subplots(2,1,figsize=(12,7),sharex=True,layout="constrained")
    axes[0].bar(x,count,color="#bd4545");axes[0].set_ylabel("Negative SP15 price hours")
    for technology,color in [("solar","#d68c00"),("wind","#18856f")]:
        shares=[]
        for period in periods:
            frame=hourly.loc[local_month==period]
            energy=frame[f"{technology}_mwh_export"]
            valid=energy.notna() & frame.SP15.notna()
            denominator=energy.loc[valid].sum()
            shares.append(energy.loc[valid & frame.SP15.lt(0)].sum()/denominator*100 if denominator>0 else np.nan)
        axes[1].plot(x,shares,"o-",color=color,label=technology.title())
    axes[1].set_ylabel("Observed export energy\nat negative prices (%)");axes[1].set_ylim(0,100)
    axes[1].set_xticks(x,periods,rotation=45,ha="right");axes[1].legend()
    fig.suptitle("Negative prices retained | energy shares use matched observed hours, including partial November")
    save(fig,"04_negative_price_exposure.png")

    fig,axes=plt.subplots(2,1,figsize=(12,8),sharex=True,layout="constrained")
    for ax,technology in zip(axes,["solar","wind"]):
        for hub,color in [("SP15","#315c9b"),("NP15","#644397"),("ZP26","#18856f")]:
            values=monthly.loc[monthly.hub.eq(hub) & monthly.technology.eq(technology)].set_index("period").reindex(periods)
            ax.plot(x,values.export_capture_price,"o-",label=hub,color=color)
        ax.axhline(0,color="gray",lw=0.8);ax.set_ylabel(f"{technology.title()} capture ($/MWh)");ax.legend()
    axes[-1].set_xticks(x,periods,rotation=45,ha="right")
    fig.suptitle("Hub sensitivity | same CAISO-wide generation, different day-ahead prices")
    save(fig,"05_hub_sensitivity.png")

    seasons=["DJF","MAM","JJA","SON"]
    fig,ax=plt.subplots(figsize=(10,5),layout="constrained")
    seasonal=tables["seasonal_capture"]
    for offset,technology,color in [(-0.18,"solar","#d68c00"),(0.18,"wind","#18856f")]:
        values=seasonal.loc[seasonal.hub.eq("SP15") & seasonal.technology.eq(technology)].set_index("period").reindex(seasons)
        heights=values.export_capture_price
        ax.bar(np.arange(4)+offset,heights,width=0.34,label=technology.title(),color=color)
        for i,value in enumerate(heights):
            if pd.isna(value): ax.text(i+offset,1,"Unavailable",rotation=90,ha="center",va="bottom",color=color)
    ax.axhline(0,color="gray",lw=0.8);ax.set_xticks(range(4),seasons);ax.set_ylabel("SP15 export capture price ($/MWh)")
    ax.set_title("2025 seasonal groups | DJF = Jan, Feb, Dec 2025; SON incomplete")
    ax.legend();save(fig,"06_seasonal_capture.png")
    return files


def write_findings(root, hourly, tables, manifest):
    monthly=tables["monthly_capture"]
    sp=monthly.loc[monthly.hub.eq("SP15")]
    june=sp.loc[sp.period.eq("2025-06")].set_index("technology")
    solar=sp.loc[sp.technology.eq("solar")]
    negative_months=solar.loc[solar.export_capture_price.lt(0),"period"].tolist()
    exposure=tables["negative_exposure"].loc[tables["negative_exposure"].hub.eq("SP15")].set_index("technology")
    groups=tables["high_output_days"].groupby("group").agg(days=("period","size"),mean_capture=("export_capture_price","mean"))
    pivot=monthly.loc[monthly.technology.eq("solar")].pivot(index="period",columns="hub",values="export_capture_price")
    spread=(pivot.NP15-pivot.SP15).dropna()
    memo=f'''# M2 findings memo — 2025 renewable capture value

**Question:** How do generation timing, negative-price exposure, and the chosen hub change the illustrative value captured by CAISO solar and wind?

**1. Solar captured less than the flat benchmark in June.** Solar export capture was **${june.loc['solar','export_capture_price']:.2f}/MWh**, versus a **${june.loc['solar','time_weighted_price']:.2f}/MWh** SP15 time-weighted price: a **${june.loc['solar','capture_discount_usd_per_mwh']:.2f}/MWh discount** ({june.loc['solar','capture_discount_pct']:.1f}%). Wind captured **${june.loc['wind','export_capture_price']:.2f}/MWh**. These are generation-weighted prices, not plant revenue.

**2. Negative prices are consequential and remain in the calculation.** There were **{int(hourly.SP15.lt(0).sum())} negative SP15 price hours**. Across {int(exposure.loc['solar','matched_hours'])} matched generation/price hours, **{exposure.loc['solar','export_share_at_negative_prices_pct']:.2f}% of observed solar export energy** and **{exposure.loc['wind','export_share_at_negative_prices_pct']:.2f}% of wind energy** occurred at negative prices. Solar monthly capture was negative in **{', '.join(negative_months)}**. This is exposure diagnosis on available observations, not a complete-year capture result or an estimate of curtailment.

**3. Hub choice changes the benchmark.** Across the {len(spread)} complete months, NP15 minus SP15 solar capture ranged from **${spread.min():.2f} to ${spread.max():.2f}/MWh**. Holding the same generation profile fixed isolates the effect of changing the price benchmark; it does not recreate nodal project settlements.

**4. High-output days have a different observed price profile.** The {int(groups.loc['Top-quartile solar output','days'])} top-quartile solar-output days had mean daily capture of **${groups.loc['Top-quartile solar output','mean_capture']:.2f}/MWh**, versus **${groups.loc['Other complete days','mean_capture']:.2f}/MWh** for the other {int(groups.loc['Other complete days','days'])} complete days. Season, demand, weather and other conditions differ. This is an association, not a causal solar-price effect or a forecasting feature.

**External context:** Berkeley Lab's 2026 workbook reports 2025 CAISO solar energy value of **$14.22/MWh**, capacity value **$26.36/MWh**, and total **$40.58/MWh** (2025 dollars). Its real-time nodal prices, plant profiles and pre-curtailment energy denominator differ from our day-ahead aggregate export proxy. Comparing energy separately is informative; numerical proximity would not validate our methodology. See [source comparison](../docs/M2_SOURCE_COMPARISON.md) for workbook cells and primary sources.

**Limits and next decision:** Two unidentified fall-back hours make November and a complete-year capture ratio unavailable. Fuel/load interval starts remain a provisional source convention; publication vintages are absent. The positive-part aggregate is not gross generation. These results motivate M3's chronological baseline-versus-ML experiment; they do not demonstrate predictive skill. The user-approved headline is export capture price, with signed-net value as a sensitivity. No model has been trained.

Evidence: `data/processed/m2_2025/` tables; analysis `{manifest['analysis_id']}`. No investment recommendation is supported.
'''
    (root/"reports/M2_FINDINGS.md").write_text(memo)
    return memo,groups


def write_review(root,hourly,tables,manifest,files,memo,groups):
    sp=tables["monthly_capture"].loc[tables["monthly_capture"].hub.eq("SP15")]
    view=sp[["period","technology","export_capture_price","time_weighted_price","capture_discount_usd_per_mwh","capture_ratio","net_value_per_net_mwh","available_hours","expected_hours","status"]]
    sections=[]
    explanations=[
        "Positive dollar discount means capture is below the flat-price benchmark. Negative capture is allowed. November has no capture point because its fuel coverage is incomplete.",
        "Means describe available hourly observations. Price averages here are ordinary averages, not capture prices. Timing patterns do not establish causation. Load is MW; generation is MWh per one-hour interval.",
        "Complete solar days only. The threshold uses realized output and is retrospective. Color represents mean load, not a model prediction or control for confounding.",
        "All negative prices are retained. Energy shares use matched available generation/price hours; partial November is labeled and is not a complete-period capture price.",
        "System generation is identical in all three scenarios; only the hub price changes. No causal or plant-specific revenue interpretation follows.",
        "DJF combines Jan, Feb and Dec of 2025, not a cross-year winter. SON is unavailable under the strict complete-period rule because of November's gaps.",
    ]
    for file,description in zip(files,explanations):
        encoded=base64.b64encode(file.read_bytes()).decode()
        sections.append(f'<section><h2>{escape(file.stem.replace("_"," "))}</h2><p>{escape(description)}</p><img alt="{escape(file.stem)}" src="data:image/png;base64,{encoded}"></section>')
    html=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>M2 capture-value review</title><style>body{{font:16px/1.55 system-ui,sans-serif;margin:32px auto;padding:0 24px;max-width:1200px;color:#172033}}h1,h2{{line-height:1.2}}section{{margin:42px 0}}img{{width:100%;height:auto}}table{{border-collapse:collapse;font-size:13px;display:block;overflow:auto}}td,th{{padding:8px;border-bottom:1px solid #ddd;text-align:right}}th{{background:#f0f3f7}}pre{{white-space:pre-wrap;background:#f6f7fa;padding:20px}}.note{{border-left:4px solid #315c9b;padding:12px 18px;background:#f1f5fa}}</style><body>
<h1>M2: renewable capture-value review</h1><p>CAISO system generation and day-ahead hubs · calendar 2025 · analysis {manifest['analysis_id']}</p>
<p class="note">Headline: export-only capture price. Signed net-output value is a sensitivity. Negative prices stay in both. These are illustrative market benchmarks, not actual project revenue, curtailment estimates, or forecasts.</p>
<p>Open the local Streamlit dashboard with <code>.venv/bin/python scripts/run_dashboard.py</code> for date, technology and hub filters. This standalone reading copy needs no running server.</p>
<h2>Formula and hand check</h2><p>Export capture = sum(export MWh × price) / sum(export MWh). For 10 MWh at $60/MWh and 30 MWh at $20/MWh: (600+600)/40 = $30/MWh. Total value is dollars; capture price is dollars per MWh.</p>
<p>Imports at negative prices are included positively in signed value: 10 MWh exported at $50/MWh and 1 MWh imported at −$20/MWh gives $500/10 = $50 export capture versus $520/9 = $57.7778 per net MWh. This assumes the hub price for imports as well as exports.</p>
<p>Benchmark = duration-weighted mean price. All delivered price intervals are one hour, so arithmetic and time-weighted averages agree even on 23/25-hour local days. Dollar discount = benchmark − capture. Ratios/percent discounts are suppressed when benchmark ≤ $1/MWh; dollar differences remain interpretable.</p>
<h2>SP15 calendar-month results</h2>{view.to_html(index=False,float_format=lambda x:f'{x:.4f}',na_rep='Unavailable')}
{''.join(sections)}
<h2>High-output day groups</h2>{groups.to_html(float_format=lambda x:f'{x:.2f}')}
<h2>Berkeley Lab reference: different valuation definition</h2>{tables['lbl_reference'].to_html(index=False)}
<p>Source: <a href="https://emp.lbl.gov/utility-scale-solar">Berkeley Lab 2026 data release</a>, workbook “Market Value (PV only)”, CAISO 2024/2025 rows. Energy and capacity values are distinct; the source uses real-time nodal prices and plant-level generation with curtailment treatment. Read <code>docs/M2_SOURCE_COMPARISON.md</code> before comparing magnitudes.</p>
<h2>Findings memo</h2><pre>{escape(memo)}</pre>
<h2>Coverage and use</h2><p>8,760 price rows per hub; 8,758 complete fuel/load hours. No missing measurement is filled with zero. Calendar-period ratios require complete coverage; the full-year headline remains unavailable. Source interval-boundary semantics and original publication vintages are unresolved. The original target 2023–2026 is conditional; the delivered sample is 2025.</p>
<p>Start with <code>docs/M2_DELIVERABLES.md</code> for file locations and run commands. The data dictionary and method define the columns. Learning checkpoint: explain why a negative capture price can coexist with a positive flat-price benchmark, and why a discount can exceed 100% without being a code error.</p></body></html>'''
    target=root/"reports/m2_review.html"
    target.write_text(html)
    audit={"analysis_id":manifest["analysis_id"],"report_code_sha256":sha256(Path(__file__).read_bytes()),
           "outputs":{str(p.relative_to(root)):sha256(p.read_bytes()) for p in files+[target,root/"reports/M2_FINDINGS.md"]}}
    (root/"reports/m2_build_manifest.json").write_text(json.dumps(audit,indent=2)+"\n")


def make_report(root,hourly,tables,manifest):
    files=make_figures(root,hourly,tables)
    memo,groups=write_findings(root,hourly,tables,manifest)
    write_review(root,hourly,tables,manifest,files,memo,groups)
    print("Generated reports/m2_review.html, reports/M2_FINDINGS.md and six figures.")
