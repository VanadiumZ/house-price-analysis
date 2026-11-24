"""Plot the literature extension directly from verified aggregate estimates."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from deep_dive_figures import CITIES, CITY_COLORS, LABEL, panel, plt, point, save, title
from literature_reviews import OUTPUT as TEXT
from literature_structure import BANDS, PRICE, RATING, ROOT
from literature_structure import OUTPUT as STRUCTURED

from airbnbstudy.artifacts import run_output, write_json
from airbnbstudy.ingest import file_sha256

OUTPUT = STRUCTURED.parent / "figures"
PARTS = {
    "neighbourhood_and_product": ("Neighbourhood / product", "#366779"),
    "physical": ("Size / configuration", "#AD573E"),
    "amenities": ("Amenities", "#589373"),
    "U_minus_X": ("Total U − X", "#192C3A"),
}
VOCABULARY = {"social": "Social interaction", "conduct": "Host conduct",
              "property": "Property", "location": "Location"}


def scale_plot(table, destination):
    plots = (PRICE, RATING, "review_scores_value", "low_4.7")
    titles = {
        PRICE: ("Advertised price", "% relative to 1 listing"),
        RATING: ("Overall rating", "Rating points relative to 1 listing"),
        "review_scores_value": ("Value rating", "Rating points relative to 1 listing"),
        "low_4.7": ("Overall rating below 4.7", "Percentage points relative to 1 listing"),
    }
    fig, axes = plt.subplots(2, 2, figsize=(10.8, 8.4))
    title(fig, "How does the contrast change across portfolio sizes?",
          "Mutually exclusive visible listing-count bands, adjusted for location, dwelling and amenities")
    for k, (ax, endpoint) in enumerate(zip(axes.flat, plots, strict=True)):
        panel(ax, x=False)
        subset = table.loc[table.metric.eq(endpoint)]
        ax.axhline(0, color="#A5AFB8", linewidth=1)
        ax.set_title(titles[endpoint][0], fontsize=11, loc="left", fontweight="bold")
        for i, city in enumerate(CITIES):
            rows = subset.loc[subset.city.eq(city)].set_index("band").loc[list(BANDS[1:])]
            rows = rows.assign(x=np.arange(len(rows))+(i-1.5)*.14)
            ok = rows.loc[rows.status.eq("ok")]
            ax.errorbar(ok.x, ok.display_coef_P,
                        yerr=[ok.display_coef_P-ok.display_ci_low, ok.display_ci_high-ok.display_coef_P],
                        color=CITY_COLORS[city], fmt="o", markersize=4.2, linewidth=1.15, capsize=2,
                        label=city.title())
            for row in rows.loc[rows.status.ne("ok")].itertuples():
                ax.text(row.x, .025, "×", color=CITY_COLORS[city], fontsize=8, ha="center",
                        transform=ax.get_xaxis_transform())
        ax.set_xticks(range(4), BANDS[1:], fontsize=9)
        ax.set_ylabel(titles[endpoint][1], fontsize=8)
        if k == 0:
            ax.legend(fontsize=8, ncol=2, frameon=False)
    save(fig, destination, "scale_bands", " •  Host-cluster 95% intervals; × = quality gate")


def gap_plot(table, destination):
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.4))
    title(fig, "What accounts for the difference between U and X?",
          "Gelbach decomposition on the same eligible sample; blocks sum to unadjusted minus adjusted")
    for ax, outcome in zip(axes, (PRICE, RATING), strict=True):
        panel(ax)
        ax.axvline(0, color="#A5AFB8", linewidth=1)
        ax.set_title(LABEL[outcome], loc="left", fontweight="bold", fontsize=11)
        labels = []
        for y, city in enumerate(CITIES):
            block = table.loc[table.city.eq(city) & table.outcome.eq(outcome)].set_index("component")
            labels.append(f"{city.title()}\n{block.N_listings.iloc[0]:,} / {block.N_hosts.iloc[0]:,}")
            for j, (name, (caption, color)) in enumerate(PARTS.items()):
                row = block.loc[name]
                point(ax, row.coef_P, y+(j-1.5)*.16, row.ci_low, row.ci_high, color,
                      marker="D" if name == "U_minus_X" else "o", label=caption if y == 0 else None)
        ax.set_yticks(range(4), labels, fontsize=8)
        ax.set_ylim(3.48, -.48)
        ax.set_xlabel("Log-price points" if outcome == PRICE else "Rating points", fontsize=9)
    axes[-1].legend(frameon=False, fontsize=7.5, ncol=2, loc="center",
                    bbox_to_anchor=(.53, -.23))
    save(fig, destination, "gap_decomposition", " •  Labels: listings / hosts; cluster intervals condition on covariates")


def rating_plot(visibility, bounds, destination):
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 5.4))
    title(fig, "Which listings have a public overall rating?",
          "Rating coverage by group and descriptive sensitivity to the unobserved ratings")
    for ax in axes:
        panel(ax)
        ax.set_ylim(3.5, -.5)
    axes[0].set_title("Public-rating coverage", loc="left", fontweight="bold", fontsize=11)
    axes[1].set_title("P − S raw average rating", loc="left", fontweight="bold", fontsize=11)
    axes[1].axvline(0, color="#A5AFB8", linewidth=1)
    labels = []
    for i, city in enumerate(CITIES):
        block = visibility.loc[visibility.city.eq(city)].set_index("group")
        labels.append(f"{city.title()}\nS {block.loc['S', 'N_main']:,} / P {block.loc['P', 'N_main']:,}")
        for j, (arm, color) in enumerate((("S", "#366779"), ("P", "#AD573E"))):
            axes[0].scatter(100*block.loc[arm, "observed_share"], i+.15*(2*j-1), color=color,
                            label=arm if i == 0 else None)
        row = bounds.loc[bounds.city.eq(city)].iloc[0]
        axes[1].hlines(i, row.lower, row.upper, color="#A9B5BF", linewidth=2)
        axes[1].scatter(row.observed_gap, i, color="#192C3A", label="Observed" if i == 0 else None, zorder=3)
    axes[0].set_yticks(range(4), labels, fontsize=8)
    axes[1].set_yticks(range(4), [city.title() for city in CITIES], fontsize=8)
    axes[0].set_xlabel("Share of listings (%)", fontsize=9)
    axes[1].set_xlabel("Rating points; line shows [1,5] missing-rating bounds", fontsize=9)
    axes[0].legend(frameon=False, fontsize=8, ncol=2, loc="upper right")
    axes[1].legend(frameon=False, fontsize=8, loc="upper right")
    save(fig, destination, "rating_observation", " •  Bounds are sensitivity scenarios")


def review_plot(table, destination):
    fig, axes = plt.subplots(1, 4, figsize=(12, 5.5), sharex=True, sharey=True)
    title(fig, "Which vocabulary is more common in Sydney reviews?",
          "Four fixed dictionaries, listing-level means, 180/365 days and at least 1/5 English reviews")
    ordered = [(365, 1), (365, 5), (180, 1), (180, 5)]
    names = []
    for window, minimum in ordered:
        row = table.loc[table.window.eq(window) & table.min_english_reviews.eq(minimum)].iloc[0]
        names.append(f"{window} days · ≥{minimum}\n{row.N_listings:,} / {row.N_hosts:,}")
    for ax, (category, name) in zip(axes, VOCABULARY.items(), strict=True):
        panel(ax)
        ax.axvline(0, color="#A5AFB8", linewidth=1)
        ax.set_title(name, loc="left", fontweight="bold", fontsize=10)
        ax.set_yticks(range(4), names, fontsize=8)
        ax.set_ylim(3.5, -.5)
        ax.set_xticks([-.1, 0, .1, .2], ["−0.1", "0", "+0.1", "+0.2"], fontsize=8)
        for i, (window, minimum) in enumerate(ordered):
            row = table.loc[table.outcome.eq(category) & table.window.eq(window)
                            & table.min_english_reviews.eq(minimum)].iloc[0]
            if row.status == "ok":
                point(ax, row.coef_P, i, row.ci_low, row.ci_high, "#346A7A")
            else:
                ax.text(.5, i, "Quality gate", transform=ax.get_yaxis_transform(), fontsize=8)
    fig.supxlabel("P − S in percentage points of weighted vocabulary", y=.078, fontsize=9)
    save(fig, destination, "review_vocabulary", " •  Labels: listings / hosts; 95% cluster intervals")


def main():
    manifests = (STRUCTURED / "run_manifest.json", TEXT / "run_manifest.json")
    for path in manifests:
        for name, checksum in json.loads(path.read_text())["artifacts"].items():
            assert file_sha256(path.parent / name) == checksum
    with run_output(OUTPUT) as destination:
        scale_plot(pd.read_csv(STRUCTURED / "scale_effects.csv"), destination)
        gap_plot(pd.read_csv(STRUCTURED / "decomposition.csv"), destination)
        rating_plot(pd.read_csv(STRUCTURED / "rating_visibility.csv"), pd.read_csv(STRUCTURED / "rating_bounds.csv"),
                    destination)
        review_plot(pd.read_csv(TEXT / "vocabulary_effects.csv"), destination)
        write_json(destination / "run_manifest.json", {
            "inputs": {str(path.relative_to(ROOT)): file_sha256(path) for path in manifests},
            "script_sha256": file_sha256(Path(__file__)),
            "artifacts": {path.name: file_sha256(path) for path in sorted(destination.glob("*.png"))},
        })
    print(OUTPUT)


if __name__ == "__main__":
    main()
