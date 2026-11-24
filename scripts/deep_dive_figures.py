"""Generate the two members' charts directly from audited aggregate tables."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from deep_dive_structured import BASE_ID, CORE, PRICE, RATING, ROOT
from deep_dive_text import BASE as E6_BASE
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import Rectangle

from airbnbstudy.artifacts import run_output, write_csv, write_json
from airbnbstudy.ingest import file_sha256

STUDY = ROOT / "reports/runs" / BASE_ID
DEEP = ROOT / "reports/deep_dive"
CITIES = ["sydney", "london", "bangkok", "tokyo"]
CITY_LABELS = {city: city.title() for city in CITIES}
CITY_COLORS = dict(zip(CITIES, ["#15616D", "#5D487E", "#AE562E", "#466239"], strict=True))
SPECS = {"U": "#8794A4", "L": "#687BA1", "X": "#15616D", "O": "#A6533F"}
LABEL = {
    PRICE: "Advertised price", RATING: "Overall rating",
    **{x: x.removeprefix("review_scores_").capitalize() for x in CORE},
    "personal_communication": "Personal communication", "positive_value": "Positive value",
    "warmth_hospitality": "Warm welcome", "noise": "Noise", "maintenance_issue": "Maintenance",
    "vader_compound": "VADER compound", "vader_negative": "VADER negative share",
}
A_TEXT = ["warmth_hospitality", "personal_communication", "local_tips", "flexible_help", "positive_value"]
B_TEXT = ["poor_communication", "dirty_room", "checkin_access_problem", "noise", "unexpected_fees",
          "listing_inaccurate", "maintenance_issue", "impersonal_service"]


def title(fig, text, subtitle):
    fig.suptitle(text, x=.085, y=.97, ha="left", fontsize=18, weight="bold", color="#172B37")
    fig.text(.085, .909, subtitle, fontsize=9.5, color="#344859", ha="left")


def save(fig, directory, name, note=""):
    fig.text(.085, .025, "Inside Airbnb  •  Sep 2026  •  Baseline groups: S = 1, P ≥ 5 visible listings  " + note,
             fontsize=8, color="#526574", ha="left")
    fig.tight_layout(rect=(.02, .062, .995, .87))
    fig.savefig(directory / f"{name}.png", dpi=170, facecolor="white")
    plt.close(fig)


def panel(ax, x=True):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.grid(axis="x" if x else "y", color="#E3E9EC", linewidth=.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def point(ax, x, y, low, high, color, marker="o", label=None):
    ax.errorbar(x, y, xerr=[[x-low], [high-x]], fmt=marker, linestyle="none", color=color,
                markersize=4.8, linewidth=1.25, capsize=2.5, label=label)


def contrast_panels(table, endpoints, specs, heading, subtitle, unit, folder, name, note=""):
    fig, axes = plt.subplots(1, len(endpoints), figsize=(max(9.35, 4.2 * len(endpoints) + 1.3), 5.55), squeeze=False)
    title(fig, heading, subtitle)
    for idx, (metric, ax) in enumerate(zip(endpoints, axes[0], strict=True)):
        panel(ax)
        ax.axvline(0, color="#B0B9C0", linewidth=1)
        median = (len(specs)-1)/2
        for j, spec in enumerate(specs):
            for i, city in enumerate(CITIES):
                val = table.loc[table.outcome.eq(metric) & table.covariate_spec.eq(spec) & table.city.eq(city)]
                if len(val) and val.iloc[0].status == "ok":
                    row = val.iloc[0]
                    point(ax, row.display_coef_P, i + .17*(j-median), row.display_ci_low, row.display_ci_high,
                          SPECS[spec], label=spec if i == 0 else None)
                elif len(val):
                    ax.text(.99, i + .17*(j-median), f"{spec} gated", transform=ax.get_yaxis_transform(),
                            fontsize=7, ha="right", va="center", color=SPECS[spec])
        labels = []
        for city in CITIES:
            x = table.loc[table.outcome.eq(metric) & table.city.eq(city) & table.covariate_spec.eq("X")]
            labels.append(f"{city.title()}\nX {int(x.iloc[0].N_listings):,} listings" if len(x) else city.title())
        ax.set_yticks(range(len(CITIES)), labels, fontsize=8)
        ax.set_ylim(len(CITIES)-.47, -.55)
        ax.set_title(LABEL[metric], loc="left", fontsize=12, weight="bold", pad=12)
        ax.set_xlabel(unit, fontsize=9)
        if idx == 0:
            ax.legend(title="Model", loc="best", frameon=False, ncol=min(4,len(specs)), fontsize=8)
    save(fig, folder, name, note)


def quantiles(folder):
    fig, ax = plt.subplots(figsize=(9.1, 5.3))
    title(fig, "A  |  The price contrast changes by market",
          "Conditional quantile regression after adjusting for neighbourhood, property type and physical attributes")
    panel(ax, x=False)
    ax.axhline(0,color="#A5B1B7",linewidth=1)
    for city in CITIES:
        data = pd.read_csv(STUDY / city / "price_quantiles.csv")
        data = data.loc[data.status.eq("ok")].sort_values("quantile")
        ax.plot(data["quantile"], data.display_coef_P, marker="o", color=CITY_COLORS[city],
                label=f"{city.title()} · {int(data.N_listings.iloc[0]):,} listings")
    ax.set_xticks([.25,.5,.75], ["25th percentile","Median","75th percentile"])
    ax.set_ylabel("Adjusted P − S advertised price (%)")
    ax.legend(frameon=False, ncol=2, loc="best")
    save(fig,folder,"A2_price_quantiles"," •  Descriptive point estimates")


def grid_plot(frame, variants, outcomes, folder, name, title_text, subtitle):
    fig, axes = plt.subplots(1, len(outcomes), figsize=(4.15*len(outcomes)+1.2, 6.9), squeeze=False)
    title(fig, title_text, subtitle)
    for col, (metric, ax) in enumerate(zip(outcomes, axes[0], strict=True)):
        block = frame.loc[frame.metric.eq(metric)]
        matrix = block.pivot(index="variant", columns="city", values="display_coef_P").reindex(index=variants, columns=CITIES)
        values = matrix.to_numpy()
        limit = max(np.nanmax(np.abs(values)), .001)
        cmap = plt.colormaps["RdBu_r"].copy()
        cmap.set_bad("#E8ECEF")
        ax.imshow(values, cmap=cmap, vmin=-limit, vmax=limit, aspect="auto")
        for i, variant in enumerate(variants):
            for j, city in enumerate(CITIES):
                cell = block.loc[block.city.eq(city) & block.variant.eq(variant)].iloc[0]
                v = values[i, j]
                color = "#102833" if not np.isfinite(v) or abs(v)/limit < .68 else "white"
                message = "Gated" if not np.isfinite(v) else f"{v:+.2f}\nN {int(cell.N_listings):,}"
                ax.text(j,i,message,ha="center",va="center",fontsize=7.8,color=color)
                if np.isfinite(v) and cell.display_ci_low <= 0 <= cell.display_ci_high:
                    ax.add_patch(Rectangle((j-.47,i-.44),.94,.88,fill=False,linestyle="--",
                                           linewidth=.75,edgecolor=color))
        ax.set_xticks(range(len(CITIES)), [x[:3].title() for x in CITIES], fontsize=8)
        ax.set_yticks(range(len(variants)), variants if col == 0 else [], fontsize=8)
        ax.tick_params(length=0)
        ax.set_title(f"{LABEL.get(metric, metric)}\n{block.display_unit.iloc[0]}", fontsize=10, weight="bold")
        for spine in ax.spines.values():
            spine.set_visible(False)
    save(fig, folder, name, " •  Dashed border: 95% CI crosses zero  •  Colors scaled within outcome")


def tails(coeff, folder):
    data = coeff.loc[coeff.covariate_spec.eq("X") & coeff.experiment_id.eq("E5")
                     & coeff.status.eq("ok") & coeff.price_policy.eq("raw")]
    fig, axes = plt.subplots(1,2,figsize=(11.5,5.5))
    title(fig,"B  |  Low-score differences across thresholds",
          "Positive differences indicate a greater low-score share for P among listings with observed ratings")
    for ax, analysis in zip(axes, ("threshold", "reviews"), strict=True):
        panel(ax, x=False)
        ax.axhline(0,color="#A5B1B7",linewidth=1)
        for city in CITIES:
            subset = data.loc[data.city.eq(city)]
            if analysis == "threshold":
                subset = subset.loc[subset.minimum_reviews.eq(0)].sort_values("low_score_threshold")
                x = subset.low_score_threshold.to_numpy()
            else:
                subset = subset.loc[subset.low_score_threshold.eq(4.7)].sort_values("minimum_reviews")
                x = subset.minimum_reviews.to_numpy()
            ax.plot(x,subset.display_coef_P,marker="o",color=CITY_COLORS[city],label=city.title())
            ax.fill_between(x,subset.display_ci_low,subset.display_ci_high,color=CITY_COLORS[city],alpha=.12)
        ax.set_title("All valid scores" if analysis == "threshold" else "Threshold held at 4.7",loc="left",weight="bold")
        if analysis == "threshold":
            ax.set_xticks([4.5,4.7,4.8])
            ax.set_xlabel("Low-score cutoff (strictly below)")
            ax.set_ylabel("Adjusted P − S (percentage points)")
            ax.legend(frameon=False, loc="best", ncol=2, fontsize=8)
        else:
            ax.set_xticks([0,5,10])
            ax.set_xlabel("Minimum total review count")
    save(fig,folder,"B2_low_score_tail"," •  Host-cluster 95% intervals  •  Listing and host N in coefficients.csv")


def dispersion(table, details, folder):
    fig, (ax, bx) = plt.subplots(1,2,figsize=(11.6,5.2))
    title(fig,"B  |  Are scores more consistent under larger hosts?",
          "City panels show observed score spread and adjusted absolute error from host-separated models")
    for axis in (ax,bx):
        panel(axis)
    for i, city in enumerate(CITIES):
        for j, arm in enumerate(("S","P")):
            row = details.loc[details.city.eq(city)&details.host_scale.eq(arm)].iloc[0]
            ax.scatter(row.score_sd,i+.18*(j-.5),s=50,color=["#15616D","#A6533F"][j],label=arm if i==0 else None)
        row = table.loc[table.city.eq(city)].iloc[0]
        if row.status=="ok":
            point(bx,row.coef_P,i,row.ci_low,row.ci_high,CITY_COLORS[city])
    ticks = [f"{city.title()}  •  {int(table.loc[table.city.eq(city),'N_listings'].iloc[0]):,}" for city in CITIES]
    for axis in (ax,bx):
        axis.set_yticks(range(len(CITIES)),ticks,fontsize=8)
        axis.set_ylim(len(CITIES)-.5,-.5)
    ax.legend(frameon=False)
    ax.set_xlabel("Observed overall-score standard deviation")
    bx.axvline(0,color="#A5B1B7",linewidth=1)
    bx.set_xlabel("Adjusted P − S absolute score error (points)")
    save(fig,folder,"B3_score_dispersion"," •  Cluster CI conditional on held-out predictions")


def tradeoff(table, folder):
    fig, axes = plt.subplots(2,2,figsize=(10.9,8.3),sharex=True,sharey=True)
    title(fig,"Shared  |  Where do price and quality move together?",
          "Both regressions use exactly the same listings with observed local prices and overall ratings")
    for ax, city in zip(axes.flat,CITIES,strict=True):
        panel(ax)
        ax.axvline(0,color="#9CAEB1",linewidth=.9)
        ax.axhline(0,color="#9CAEB1",linewidth=.9)
        data = table.loc[table.city.eq(city)].set_index("outcome")
        p, q = data.loc[PRICE],data.loc[RATING]
        ax.set_title(f"{city.title()} · {int(p.N_listings):,} listings / {int(p.N_hosts):,} hosts",loc="left",
                     fontsize=10,weight="bold")
        if p.status=="ok" and q.status=="ok":
            ax.errorbar(p.display_coef_P,q.display_coef_P,
                        xerr=[[p.display_coef_P-p.display_ci_low],[p.display_ci_high-p.display_coef_P]],
                        yerr=[[q.display_coef_P-q.display_ci_low],[q.display_ci_high-q.display_coef_P]],
                        fmt="o",color=CITY_COLORS[city],capsize=3,markersize=6)
        else:
            ax.text(.5,.5,"Coverage or support gate failed",ha="center",transform=ax.transAxes)
    for axis in axes[-1]:
        axis.set_xlabel("Adjusted P − S advertised price (%)")
    for axis in axes[:,0]:
        axis.set_ylabel("Adjusted P − S overall score")
    save(fig,folder,"shared_tradeoff"," •  Separate 95% cluster intervals on the two axes")


def classifier_plot(table, folder):
    base = pd.read_csv(E6_BASE / "nlp_eval.csv").assign(applied=lambda frame: frame.passes)
    both = pd.concat([base,table],ignore_index=True)
    names = list(both.model.unique())
    labels = A_TEXT+B_TEXT
    f1 = both.pivot(index="label",columns="model",values="F1").reindex(index=labels,columns=names)
    fig,ax = plt.subplots(figsize=(11.2,8.1))
    title(fig,"Text  |  What survived the classification gates?",
          "F1 on the reused 118-review / 79-host holdout. New margins chosen on training hosts only")
    cmap=plt.colormaps["Blues"].copy()
    cmap.set_bad("#E7EBEE")
    im=ax.imshow(f1.to_numpy(),vmin=0,vmax=1,cmap=cmap,aspect="auto")
    for i,label in enumerate(labels):
        for j,name in enumerate(names):
            row=both.loc[both.label.eq(label)&both.model.eq(name)]
            if row.empty:
                continue
            value=row.iloc[0]
            ax.text(j,i,f"{value.F1:.2f}" if pd.notna(value.F1) else "—",ha="center",va="center",
                    color="white" if value.F1>.58 else "#213946",fontsize=9)
            if value.applied:
                ax.add_patch(Rectangle((j-.47,i-.46),.94,.92,fill=False,edgecolor="#BE713E",linewidth=1.8))
    ax.set_yticks(range(len(labels)),[x.replace("_"," ") for x in labels],fontsize=9)
    ax.set_xticks(range(len(names)),[x.replace("balanced ","").replace(" logistic","\nlogistic")
                                    .replace(" linear SVM","\nlinear SVM") for x in names],fontsize=8)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.colorbar(im,ax=ax,shrink=.7,pad=.025,label="F1")
    save(fig,folder,"text_validation"," •  Sydney only  •  Orange outlines: applied after the fixed gates")


def text_windows(frame, outcome_names, header, folder, name):
    table = frame.loc[frame.outcome.isin(outcome_names)&frame.status.eq("ok")].copy()
    table["label"] = table.apply(lambda r: f"{LABEL[r.outcome]} · {r.measurement}",axis=1)
    keys = list(dict.fromkeys(table.label))
    variants = [(365,1),(365,5),(180,1),(180,5)]
    palette=["#15616D","#547D9E","#A6533F","#AD8752"]
    fig,ax = plt.subplots(figsize=(10.4, max(5.4, .66*len(keys)+1.9)))
    title(fig,header,"Host-cluster 95% intervals for Sydney English reviews; only qualifying theme models")
    panel(ax)
    ax.axvline(0,color="#A5B1B7",linewidth=1)
    for j,(days,minimum) in enumerate(variants):
        values=table.loc[table.window.eq(days)&table.min_english_reviews.eq(minimum)].set_index("label")
        for i,key in enumerate(keys):
            if key in values.index:
                row=values.loc[key]
                point(ax,row.display_coef_P,i+.14*(j-1.5),row.display_ci_low,row.display_ci_high,palette[j],
                      label=f"{days} days · ≥{minimum} English reviews" if i==0 else None)
    ax.set_yticks(range(len(keys)),keys,fontsize=9)
    ax.set_ylim(len(keys)-.45,-.55)
    ax.set_xlabel("Adjusted P − S (percentage points)")
    ax.legend(frameon=False,ncol=2,fontsize=8)
    save(fig,folder,name," •  N listings, hosts and reviews are reported for each point in text_effects.csv")


def selection_scenarios(folder):
    rows = []
    for city in CITIES:
        choices = pd.read_csv(STUDY / city / "choice_scenarios.csv")
        share = choices.loc[choices.group.eq("P")].assign(city=city)
        rows.append(share.assign(winner_pct=100 * share.winner_share_sum/share.N_strata))
    table = pd.concat(rows,ignore_index=True)
    fig,ax=plt.subplots(figsize=(10.1,5.1))
    title(fig,"Shared  |  Price and quality priorities change the shortlist",
          "P share of winning candidate weight across equally weighted comparable strata")
    panel(ax,x=False)
    modes=["budget","cleanliness","communication","equal"]
    for j,city in enumerate(CITIES):
        row=table.loc[table.city.eq(city)].set_index("scenario").loc[modes]
        ax.bar(np.arange(4)+(j-1.5)*.18,row.winner_pct,width=.17,color=CITY_COLORS[city],
               label=f"{city.title()} · {row.N_strata.iloc[0]} strata")
    ax.axhline(50,color="#526574",linestyle="--",linewidth=.9)
    ax.set_xticks(range(4),[x.title() for x in modes])
    ax.set_ylabel("P share (%)")
    ax.set_ylim(0,86)
    ax.legend(ncol=2,frameon=False,fontsize=8)
    save(fig,folder,"shared_traveller_scenarios"," •  Ties share weight within stratum")


def prediction_comparison(metrics, folder):
    within = metrics.loc[metrics.evaluation.eq("GroupKFold out-of-fold") & metrics.spec.ne("M0")]
    transfer = metrics.loc[metrics.evaluation.eq("city transfer") & metrics.outcome.eq(RATING)]
    models = {"Ridge": "Ridge", "HistGradientBoosting": "Histogram gradient boosting"}
    changes = transfer.pivot(index=["model", "train_city", "test_city"], columns="spec", values="RMSE")
    changes = changes.M1 - changes.M0
    norm = TwoSlopeNorm(vmin=-.025, vcenter=0, vmax=.025)
    fig, axes = plt.subplots(1, 3, figsize=(14, 5.7), gridspec_kw={"width_ratios": [1.45, 1, 1]})
    title(fig, "Shared  |  Does host scale improve rating prediction?",
          "M1 adds host scale to listing attributes (M0); M2 also adds same-snapshot host status")
    ax = axes[0]
    panel(ax)
    ax.set_title("Host-held-out folds", loc="left", fontweight="bold", fontsize=11)
    ax.axvline(0, color="#B0B9C0", linewidth=1)
    labels = []
    for i, ((outcome, model), rows) in enumerate(within.groupby(["outcome", "model"], sort=False)):
        scores = rows.set_index("spec")
        labels.append(f"{LABEL[outcome]} · {int(rows.N.iloc[0]):,}\n{models[model]}")
        for j, (name, color) in enumerate((("M1", SPECS["X"]), ("M2", SPECS["O"]))):
            row = scores.loc[name]
            point(ax, row.RMSE_diff_vs_M0, i + .15 * (2*j-1), row.RMSE_diff_ci_low, row.RMSE_diff_ci_high,
                  color, label=name if i == 0 else None)
    ax.set_yticks(range(4), labels, fontsize=8)
    ax.set_ylim(3.55, -.55)
    ax.set_xticks([-.020, -.015, -.010, -.005, 0], ["−0.020", "−0.015", "−0.010", "−0.005", "0"], fontsize=8)
    ax.set_xlim(-.0205, .001)
    ax.set_xlabel("RMSE change vs M0 (rating points)", fontsize=9)
    ax.legend(frameon=False, loc="lower right", ncol=2, fontsize=8)
    transfer_titles = ("City transfer · Ridge", "City transfer · Gradient boosting")
    for ax, model, heading in zip(axes[1:], models, transfer_titles, strict=True):
        matrix = changes.loc[model].unstack().reindex(index=CITIES, columns=CITIES)
        ax.imshow(matrix, cmap="RdBu_r", norm=norm)
        ax.set_title(heading, loc="left", fontweight="bold", fontsize=10)
        ax.set_xticks(range(4), CITY_LABELS.values(), fontsize=8, rotation=25)
        ax.set_yticks(range(4), CITY_LABELS.values(), fontsize=8)
        ax.set_xlabel("Test city", fontsize=9)
        ax.set_ylabel("Train city", fontsize=9)
        for i in range(4):
            for j in range(4):
                val = matrix.iloc[i, j]
                label = f"{val:+.4f}" if pd.notna(val) else "—"
                ax.text(j, i, label, ha="center", va="center", fontsize=8,
                        color="white" if pd.notna(val) and abs(val) > .017 else "#172B37")
    save(fig, folder, "shared_prediction", " •  City transfer: overall-score RMSE (M1 minus M0); negative is better")


def main():
    source = pd.read_csv(STUDY / "coefficients.csv")
    primary = source.loc[source.minimum_reviews.eq(0) & source.price_policy.eq("raw")]
    structured = DEEP / "structured"
    text = DEEP / "text"
    manifests = [path / "run_manifest.json" for path in (structured, text)]
    for path in manifests:
        for name,digest in json.loads(path.read_text())["artifacts"].items():
            assert file_sha256(path.parent/name) == digest
    s = pd.read_csv(structured / "sensitivity.csv")
    joint = pd.read_csv(structured / "same_sample_tradeoff.csv")
    disp = pd.read_csv(structured / "score_dispersion_effects.csv")
    details = pd.read_csv(structured / "score_dispersion_descriptive.csv")
    models = pd.read_csv(text / "classifier_checks.csv")
    themes = pd.read_csv(text / "text_effects.csv")
    metrics = pd.read_csv(STUDY / "ml_metrics.csv")
    with run_output(DEEP / "figures") as dest:
        contrast_panels(primary,[PRICE],list(SPECS),"A  |  Advertised price by market and specification",
                        "U unadjusted · L location and type · X physical attributes · O overlap population",
                        "P − S advertised price (%)",dest,"A1_price_models"," •  Host-cluster 95% intervals")
        quantiles(dest)
        contrast_panels(primary,CORE[:2],["X","O"],"A  |  Communication and value ratings",
                        "X adjusts observable structure; O checks associations in the overlapping population",
                        "P − S rating points",dest,"A3_value_communication"," •  Host-cluster 95% intervals")
        contrast_panels(primary,CORE[2:],["X","O"],"B  |  Does standardization show up in service ratings?",
                        "Five-star scores for cleanliness, check-in and description accuracy",
                        "P − S rating points",dest,"B1_service_ratings"," •  Host-cluster 95% intervals")
        tails(source,dest)
        dispersion(disp,details,dest)
        variants = list(s.loc[s.family.isin(["baseline","portfolio","population"]),"variant"].drop_duplicates())
        grid_plot(s,variants,[PRICE,CORE[1]],dest,"A4_sensitivity","A  |  Price and value under the full sensitivity grid",
                  "One change at a time from the original population or portfolio definition")
        grid_plot(s,variants,[RATING,"low_4.7"],dest,"B4_sensitivity","B  |  Rating and low-score sensitivity",
                  "Same variants, same gates, every city shown")
        subgroups = list(s.loc[s.family.isin(["product","capacity"]),"variant"].drop_duplicates())
        grid_plot(s,subgroups,[PRICE,CORE[1],RATING],dest,"shared_subgroups",
                  "Shared  |  Which dwelling types drive the differences?",
                  "Exploratory prespecified strata: apartment, house and three capacity bands")
        tradeoff(joint,dest)
        selection_scenarios(dest)
        prediction_comparison(metrics, dest)
        classifier_plot(models,dest)
        text_windows(themes,A_TEXT,"A  |  Positive review themes across windows and review floors",dest,"A5_positive_text")
        text_windows(themes,B_TEXT+["vader_negative"],"B  |  Complaint themes and overall negative sentiment",dest,"B5_negative_text")
        reference = primary.loc[primary.covariate_spec.isin(["X","O"])
                                & primary.outcome.isin([PRICE,*CORE])]
        write_csv(dest / "figure_reference.csv", reference)
        write_json(dest / "run_manifest.json", {"base_run": BASE_ID, "inputs": {
            str(path.relative_to(ROOT)): file_sha256(path) for path in [*manifests, STUDY / "run_manifest.json"]
        }, "script_sha256": file_sha256(Path(__file__)),
            "artifacts": {f.name: file_sha256(f) for f in sorted(dest.iterdir())}})
    print(DEEP / "figures")


if __name__ == "__main__":
    main()
