"""Figures generated directly from model and welfare result tables."""

from __future__ import annotations

import shutil
from pathlib import Path
from textwrap import fill

import matplotlib
import numpy as np
import pandas as pd

from alan_ces.config import AnalysisConfig
from alan_ces.io import DataContractError, read_csv, sha256_file
from alan_ces.models import ModelFit, ModelSuite
from alan_ces.validation import (
    PROXY_COLUMN,
    TARGET_COLUMNS,
    compute_validation_correlations,
    validation_pairs,
)

matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

JOURNAL_FULL_WIDTH_IN = 7.48
JOURNAL_FULL_PAGE_HEIGHT_IN = 8.70
WELFARE_FIGURE_HEIGHT_IN = 8.20
PUBLICATION_DPI = 600
ALR_COLOR = "#525252"
BORTLE_COLOR = "#d73027"
FIGURE_METADATA = {"Software": "alan-ces analysis workflow"}
ORIGINAL_FIGURE_3_SIZE_IN = (15.6, 18.0)

COEFFICIENT_LABELS = {
    "log_t_cost_z": "Travel cost (log)",
    "tmin_z": "Minimum temperature",
    "prcp_z": "Precipitation",
    "wspd_z": "Wind speed",
    "bortle_observed_cont_z": "Bortle-like index",
    "alr_mean_all_sky_calibrated_z": "Calibrated mean all-sky ALR",
}


def _coefficient_frame(fit: ModelFit) -> pd.DataFrame:
    terms = [term for term in COEFFICIENT_LABELS if term in fit.result.params]
    return pd.DataFrame(
        {
            "term": terms,
            "label": [COEFFICIENT_LABELS[term] for term in terms],
            "coefficient": [float(fit.result.params[term]) for term in terms],
            "standard_error": [float(fit.result.bse[term]) for term in terms],
        }
    )


def _wrapped_axis_labels(labels: pd.Series, *, width: int) -> list[str]:
    """Wrap long Figure 4 y-axis labels without splitting words or hyphenated terms."""
    return [
        fill(
            str(label),
            width=width,
            break_long_words=False,
            break_on_hyphens=False,
        )
        for label in labels
    ]


def plot_model_and_values(
    config: AnalysisConfig, suite: ModelSuite, specified_change_wtp: pd.DataFrame
) -> Path:
    """Generate the journal-width coefficient/value four-panel figure from one run."""
    figure_dir = config.output_path("figures_dir")
    figure_dir.mkdir(parents=True, exist_ok=True)
    output = figure_dir / "model_results_combined_alr_bortle.png"

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(JOURNAL_FULL_WIDTH_IN, 6.80),
        constrained_layout=True,
        gridspec_kw={"width_ratios": (1.02, 0.98)},
    )
    panels = [
        (suite["alr"], "ALR", ALR_COLOR),
        (suite["bortle_residual"], "Bortle", BORTLE_COLOR),
    ]
    panel_labels = (("A", "B"), ("C", "D"))
    for row, (fit, title, color) in enumerate(panels):
        coefficients = _coefficient_frame(fit).iloc[::-1]
        y = np.arange(len(coefficients))
        coefficient_ax = axes[row, 0]
        value_ax = axes[row, 1]
        coefficient_ax.errorbar(
            coefficients["coefficient"],
            y,
            xerr=1.96 * coefficients["standard_error"],
            fmt="o",
            color=color,
            ecolor=color,
            markersize=4.6,
            elinewidth=1.2,
            capsize=2.5,
        )
        coefficient_ax.axvline(0, color="#252525", linewidth=0.8)
        coefficient_ax.set_yticks(
            y,
            _wrapped_axis_labels(coefficients["label"], width=18),
        )
        coefficient_ax.set_ylim(-0.55, len(coefficients) - 0.25)
        coefficient_ax.set_title(
            f"{panel_labels[row][0]}. {title}\nStandardized coefficients",
            fontsize=9.5,
            fontweight="bold",
        )
        coefficient_ax.set_xlabel("Coefficient (95% CI)", fontsize=8.5)

        values = specified_change_wtp.loc[
            specified_change_wtp["model"].eq(fit.name)
        ].copy()
        values = values.iloc[::-1]
        bars = value_ax.barh(
            np.arange(len(values)),
            values["specified_change_wtp_usd_per_chosen_trip"],
            color=color,
            alpha=0.88,
        )
        scenario_labels = (
            values["scenario"]
            .str.replace("minimum temperature +1 C", "Minimum temperature +1 °C", regex=False)
            .str.replace("precipitation reduced to zero", "Precipitation reduced to zero", regex=False)
            .str.replace("wind speed -5 km/h", "Wind speed −5 km h⁻¹", regex=False)
            .str.replace(
                "calibrated mean all-sky ALR -0.1",
                "Calibrated mean all-sky ALR −0.1",
                regex=False,
            )
            .str.replace("Bortle index -1 class", "Bortle-like index −1", regex=False)
        )
        value_ax.set_yticks(
            np.arange(len(values)),
            _wrapped_axis_labels(scenario_labels, width=23),
        )
        value_ax.set_ylim(-0.55, len(values) - 0.25)
        value_ax.set_title(
            f"{panel_labels[row][1]}. {title}\nWTP for specified changes",
            fontsize=9.5,
            fontweight="bold",
        )
        value_ax.set_xlabel("Implied WTP (2021 USD per chosen trip)", fontsize=8.5)
        value_ax.axvline(0, color="#252525", linewidth=0.8)
        value_ax.bar_label(
            bars,
            labels=[
                f"${value:,.0f}"
                for value in values["specified_change_wtp_usd_per_chosen_trip"]
            ],
            padding=3,
            fontsize=8.0,
        )
        value_ax.set_xlim(
            0,
            float(values["specified_change_wtp_usd_per_chosen_trip"].max()) * 1.22,
        )

        for ax in (coefficient_ax, value_ax):
            ax.tick_params(axis="both", labelsize=8.0)
            ax.grid(axis="x", linestyle="--", linewidth=0.6, alpha=0.3)
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)

    fig.align_ylabels(axes[:, 0])
    fig.savefig(
        output,
        dpi=PUBLICATION_DPI,
        facecolor="white",
        metadata=FIGURE_METADATA,
    )
    plt.close(fig)
    return output


def plot_welfare_ranges(config: AnalysisConfig, monthly: pd.DataFrame) -> Path:
    """Plot park-level welfare ranges at full-page journal dimensions."""
    settings = config.raw["welfare"]
    months = [int(month) for month in settings["months"]]
    subset = monthly.loc[monthly["month"].isin(months)].copy()
    aggregate = (
        subset.groupby("park_name", observed=True)
        .agg(
            bortle_loss_lower=("bortle_loss_lower", "sum"),
            bortle_loss_upper=("bortle_loss_upper", "sum"),
            alr_loss_lower=("alr_loss_lower", "sum"),
            alr_loss_upper=("alr_loss_upper", "sum"),
        )
        .sort_values("bortle_loss_upper")
    )
    figure_dir = config.output_path("figures_dir")
    figure_dir.mkdir(parents=True, exist_ok=True)
    output = figure_dir / "welfare_loss_combined_range_plot_sd_shock.png"

    y = np.arange(len(aggregate))
    fig, ax = plt.subplots(
        figsize=(JOURNAL_FULL_WIDTH_IN, WELFARE_FIGURE_HEIGHT_IN),
        constrained_layout=True,
    )
    for offset, prefix, color in [
        (-0.14, "alr", ALR_COLOR),
        (0.14, "bortle", BORTLE_COLOR),
    ]:
        lower = aggregate[f"{prefix}_loss_lower"].to_numpy() / 1e6
        upper = aggregate[f"{prefix}_loss_upper"].to_numpy() / 1e6
        ax.hlines(y + offset, lower, upper, color=color, linewidth=2.4, alpha=0.72)
        ax.scatter(
            lower,
            y + offset,
            s=24,
            facecolor="white",
            edgecolor=color,
            linewidth=1.0,
            zorder=3,
        )
        ax.scatter(
            upper,
            y + offset,
            s=24,
            facecolor=color,
            edgecolor=color,
            linewidth=1.0,
            zorder=3,
        )
    ax.set_yticks(y, [_park_label(name) for name in aggregate.index])
    ax.set_xlabel("Estimated welfare at risk (million 2021 USD)", fontsize=9)
    ax.set_title(
        "Welfare at risk under a +0.1 park-specific SD degradation shock",
        fontsize=10.5,
        fontweight="bold",
        pad=9,
    )
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _position: f"{value:g}"))
    ax.grid(axis="x", linestyle="--", linewidth=0.65, alpha=0.35)
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", labelsize=8)
    ax.tick_params(axis="y", labelsize=8.2, length=0, pad=4)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.margins(y=0.012)
    legend_handles = [
        Line2D([0], [0], color=ALR_COLOR, linewidth=2.4, label="ALR"),
        Line2D([0], [0], color=BORTLE_COLOR, linewidth=2.4, label="Bortle-like index"),
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markerfacecolor="white",
            markeredgecolor="#252525",
            markersize=5,
            label="Lower bound",
        ),
        Line2D(
            [0],
            [0],
            marker="o",
            linestyle="none",
            markerfacecolor="#252525",
            markeredgecolor="#252525",
            markersize=5,
            label="Upper bound",
        ),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower right",
        ncol=2,
        frameon=False,
        fontsize=8.0,
        columnspacing=1.2,
        handlelength=2.2,
    )
    fig.savefig(
        output,
        dpi=PUBLICATION_DPI,
        facecolor="white",
        metadata=FIGURE_METADATA,
    )
    plt.close(fig)
    return output


def _park_label(value: object) -> str:
    """Create compact deterministic site labels without changing the source table."""
    label = str(value).replace("_", " ")
    replacements = (
        ("National Park and Preserve", "NPP"),
        ("National Conservation Area", "NCA"),
        ("National Historical Park", "NHP"),
        ("National Historic Park", "NHP"),
        ("National Recreation Area", "NRA"),
        ("National Wildlife Refuge", "NWR"),
        ("National Monument", "NM"),
        ("National Preserve", "NPr"),
        ("National Park", "NP"),
        ("State Park", "SP"),
    )
    for source, abbreviation in replacements:
        label = label.replace(source, abbreviation)
    label = label.replace(
        "Flagstaff Area NMs (Wupatki, Sunset Crater Volcano, and Walnut Canyon NMs)",
        "Flagstaff Area NMs",
    )
    label = label.replace("Black Canyon of the Gunnison NP", "Black Canyon NP")
    label = label.replace("Salinas Pueblo Missions NM", "Salinas Missions NM")
    return label


def _figure_3_park_label(value: object) -> str:
    """Apply the exact abbreviations used in the original Figure 3 notebook."""
    label = str(value).replace("_", " ")
    label = label.replace(
        "Flagstaff Area National Monuments "
        "(Wupatki, Sunset Crater Volcano, and Walnut Canyon National Monuments)",
        "Flagstaff Area NMs",
    )
    replacements = (
        ("State Park", "SP"),
        ("National Park", "NP"),
        ("National Monument", "NM"),
        ("National Recreation Area", "NRA"),
        ("National Conservation Area", "NCA"),
        ("National Historical Park", "NHP"),
        ("NP and Preserve", "NP&P"),
        ("National Preserve", "NPr"),
        ("National Wildlife Refuge", "NWR"),
    )
    for source, abbreviation in replacements:
        label = label.replace(source, abbreviation)
    return label


def bortle_site_summary(
    sky: pd.DataFrame,
    sites: pd.DataFrame,
    *,
    excluded_park_units: tuple[int, ...] = (),
) -> pd.DataFrame:
    """Calculate site summaries after excluding class-9 (obscured) nights."""
    sky_required = {
        "park_unit",
        "date_utc",
        "bortle_observed_class",
        "bortle_observed_cont",
    }
    site_required = {"park_unit", "park_name"}
    missing_sky = sorted(sky_required - set(sky.columns))
    missing_sites = sorted(site_required - set(sites.columns))
    if missing_sky or missing_sites:
        raise DataContractError(
            "Bortle distribution inputs are missing columns: "
            + ", ".join(missing_sky + missing_sites)
        )

    frame = sky.loc[:, sorted(sky_required)].copy()
    frame["park_unit"] = pd.to_numeric(frame["park_unit"], errors="coerce")
    for column in ("bortle_observed_class", "bortle_observed_cont"):
        source = frame[column]
        frame[column] = pd.to_numeric(source, errors="coerce")
        malformed = source.notna() & frame[column].isna()
        if malformed.any():
            raise DataContractError(f"Bortle-like panel contains nonnumeric {column} values")
    frame["date_utc"] = pd.to_datetime(frame["date_utc"], errors="coerce")
    if frame[["park_unit", "date_utc"]].isna().any().any():
        raise DataContractError("Bortle-like panel contains invalid park/date keys")
    frame["park_unit"] = frame["park_unit"].astype(int)
    frame = frame.loc[~frame["park_unit"].isin(excluded_park_units)].copy()
    if frame.duplicated(["park_unit", "date_utc"]).any():
        raise DataContractError("Bortle-like panel has duplicate park-night rows")
    nonmissing_class = frame["bortle_observed_class"].dropna()
    if nonmissing_class.empty or not nonmissing_class.between(1.0, 9.0, inclusive="both").all():
        raise DataContractError("Observed Bortle classes must contain finite values on 1--9")
    nonmissing = frame["bortle_observed_cont"].dropna()
    if nonmissing.empty or not nonmissing.between(1.0, 9.0, inclusive="both").all():
        raise DataContractError("Bortle-like index must contain finite values on 1--9")

    source_park_units = set(frame["park_unit"])
    frame = frame.loc[
        frame["bortle_observed_class"].lt(9) & frame["bortle_observed_cont"].notna()
    ].copy()
    filtered_park_units = set(frame["park_unit"])
    if missing := sorted(source_park_units - filtered_park_units):
        raise DataContractError(
            "Sites lack Bortle-like observations after excluding class-9 nights: "
            f"{missing}"
        )

    registry = sites.loc[:, ["park_unit", "park_name"]].copy()
    registry["park_unit"] = pd.to_numeric(registry["park_unit"], errors="coerce")
    if registry.isna().any().any():
        raise DataContractError("Site registry contains invalid park units or names")
    registry["park_unit"] = registry["park_unit"].astype(int)
    registry = registry.loc[~registry["park_unit"].isin(excluded_park_units)]
    if registry["park_unit"].duplicated().any():
        raise DataContractError("Site registry has duplicate park units")

    frame = frame.merge(registry, on="park_unit", how="left", validate="many_to_one")
    if frame["park_name"].isna().any():
        missing = sorted(frame.loc[frame["park_name"].isna(), "park_unit"].unique())
        raise DataContractError(f"Bortle-like sites absent from registry: {missing}")
    summary = (
        frame.groupby(["park_unit", "park_name"], observed=True)["bortle_observed_cont"]
        .agg(
            n="count",
            minimum="min",
            first_quartile=lambda values: values.quantile(0.25),
            median="median",
            third_quartile=lambda values: values.quantile(0.75),
            maximum="max",
        )
        .reset_index()
    )
    if len(summary) != frame["park_unit"].nunique():
        raise DataContractError("At least one site lacks a plottable Bortle-like value")
    summary["site_label"] = summary["park_name"].map(_park_label)
    return summary.sort_values(["median", "park_name", "park_unit"], kind="mergesort").reset_index(
        drop=True
    )


def plot_bortle_distribution_by_site(config: AnalysisConfig) -> Path:
    """Regenerate the supplemental distribution from class-1--8 nights."""
    sky = read_csv(
        config.input_path("sky_panel"),
        required_columns=[
            "park_unit",
            "date_utc",
            "bortle_observed_class",
            "bortle_observed_cont",
        ],
        usecols=[
            "park_unit",
            "date_utc",
            "bortle_observed_class",
            "bortle_observed_cont",
        ],
    )
    sites = read_csv(
        config.input_path("site_locations"),
        required_columns=["park_unit", "park_name"],
        usecols=["park_unit", "park_name"],
    )
    summary = bortle_site_summary(sky, sites, excluded_park_units=config.excluded_park_units)
    expected_sites = int(config.benchmarks.get("environment_sites", len(summary))) - len(
        config.excluded_park_units
    )
    if len(summary) != expected_sites:
        raise DataContractError(
            f"Bortle distribution expected {expected_sites} sites, observed {len(summary)}"
        )

    figure_dir = config.output_path("figures_dir")
    figure_dir.mkdir(parents=True, exist_ok=True)
    output = figure_dir / "bortle_index_distribution_by_site.png"
    y = np.arange(len(summary))
    fig, ax = plt.subplots(figsize=(11.5, 15.5), constrained_layout=True)
    ax.hlines(
        y,
        summary["minimum"],
        summary["maximum"],
        color="#fddbc7",
        linewidth=3,
        label="Min--max",
        zorder=1,
    )
    ax.hlines(
        y,
        summary["first_quartile"],
        summary["third_quartile"],
        color="#ef8a62",
        linewidth=9,
        label="Interquartile range",
        zorder=2,
    )
    ax.scatter(
        summary["median"],
        y,
        color="#d73027",
        edgecolor="black",
        linewidth=0.8,
        s=65,
        label="Median",
        zorder=3,
    )
    ax.set_yticks(y, summary["site_label"])
    ax.invert_yaxis()
    ax.set_xlim(0.8, 9.2)
    ax.set_xticks(np.arange(1, 10))
    ax.set_xlabel("Bortle-like index (1 = darker, 9 = brighter/poorer viewing)")
    ax.set_title("Bortle-like index distribution by site (classes 1-8)")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=True)
    fig.savefig(
        output,
        dpi=300,
        bbox_inches="tight",
        metadata=FIGURE_METADATA,
    )
    plt.close(fig)
    return output


def spatiotemporal_bortle_alr_data(
    sky: pd.DataFrame,
    alr: pd.DataFrame,
    sites: pd.DataFrame,
    *,
    excluded_park_units: tuple[int, ...] = (),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Align the versioned nightly Bortle-like and ALR panels for Figure 3.

    Figure 3 follows the original notebook convention: each site's Bortle-like
    summary is the median continuous index among observations assigned classes
    1--8. Class-9 observations are replaced with that site-specific median for
    display only. The source continuous index remains in the returned nightly
    table so the transformation is auditable.
    """
    sky_columns = {
        "park_unit",
        "date_utc",
        "bortle_observed_class",
        "bortle_observed_cont",
    }
    alr_columns = {
        "park_unit",
        "survey_date",
        "alr_mean_all_sky_calibrated",
    }
    site_columns = {"park_unit", "park_name"}
    missing = sorted(
        (sky_columns - set(sky.columns))
        | (alr_columns - set(alr.columns))
        | (site_columns - set(sites.columns))
    )
    if missing:
        raise DataContractError(
            "Spatiotemporal figure inputs are missing columns: " + ", ".join(missing)
        )

    sky_frame = sky.loc[:, sorted(sky_columns)].copy()
    sky_frame["park_unit"] = pd.to_numeric(sky_frame["park_unit"], errors="coerce")
    sky_frame["date_utc"] = pd.to_datetime(sky_frame["date_utc"], errors="coerce")
    source_bortle = sky_frame["bortle_observed_cont"]
    sky_frame["bortle_observed_cont"] = pd.to_numeric(source_bortle, errors="coerce")
    malformed_bortle = source_bortle.notna() & sky_frame["bortle_observed_cont"].isna()
    if malformed_bortle.any():
        raise DataContractError("Bortle-like panel contains nonnumeric index values")
    source_bortle_class = sky_frame["bortle_observed_class"]
    sky_frame["bortle_observed_class"] = pd.to_numeric(
        source_bortle_class, errors="coerce"
    )
    malformed_bortle_class = (
        source_bortle_class.notna() & sky_frame["bortle_observed_class"].isna()
    )
    if malformed_bortle_class.any():
        raise DataContractError("Bortle-like panel contains nonnumeric class values")
    if sky_frame[["park_unit", "date_utc"]].isna().any().any():
        raise DataContractError("Bortle-like panel contains invalid park/date keys")
    sky_frame["park_unit"] = sky_frame["park_unit"].astype(int)
    sky_frame = sky_frame.loc[~sky_frame["park_unit"].isin(excluded_park_units)].copy()
    if sky_frame.duplicated(["park_unit", "date_utc"]).any():
        raise DataContractError("Bortle-like panel has duplicate park-night rows")
    observed_bortle = sky_frame["bortle_observed_cont"].dropna()
    if observed_bortle.empty or not observed_bortle.between(1.0, 9.0, inclusive="both").all():
        raise DataContractError("Bortle-like index must contain finite values on 1--9")
    observed_bortle_class = sky_frame["bortle_observed_class"].dropna()
    if (
        observed_bortle_class.empty
        or not observed_bortle_class.between(1.0, 9.0, inclusive="both").all()
        or not np.allclose(observed_bortle_class, np.rint(observed_bortle_class))
    ):
        raise DataContractError("Bortle-like class must contain integer values on 1--9")
    if sky_frame["bortle_observed_cont"].isna().ne(
        sky_frame["bortle_observed_class"].isna()
    ).any():
        raise DataContractError(
            "Bortle-like continuous and class values must have matching missingness"
        )
    sky_frame["bortle_observed_class"] = sky_frame["bortle_observed_class"].astype("Int64")

    alr_frame = alr.loc[:, sorted(alr_columns)].copy().rename(columns={"survey_date": "date_utc"})
    alr_frame["park_unit"] = pd.to_numeric(alr_frame["park_unit"], errors="coerce")
    alr_frame["date_utc"] = pd.to_datetime(alr_frame["date_utc"], errors="coerce")
    source_alr = alr_frame["alr_mean_all_sky_calibrated"]
    alr_frame["alr_mean_all_sky_calibrated"] = pd.to_numeric(source_alr, errors="coerce")
    malformed_alr = source_alr.notna() & alr_frame["alr_mean_all_sky_calibrated"].isna()
    if malformed_alr.any() or alr_frame.isna().any().any():
        raise DataContractError("ALR panel contains invalid or missing park-night values")
    alr_frame["park_unit"] = alr_frame["park_unit"].astype(int)
    alr_frame = alr_frame.loc[~alr_frame["park_unit"].isin(excluded_park_units)].copy()
    if alr_frame.duplicated(["park_unit", "date_utc"]).any():
        raise DataContractError("ALR panel has duplicate park-night rows")
    if (
        not np.isfinite(alr_frame["alr_mean_all_sky_calibrated"]).all()
        or (alr_frame["alr_mean_all_sky_calibrated"] < 0.0).any()
    ):
        raise DataContractError("Calibrated ALR values must be finite and nonnegative")

    registry = sites.loc[:, ["park_unit", "park_name"]].copy()
    registry["park_unit"] = pd.to_numeric(registry["park_unit"], errors="coerce")
    if registry.isna().any().any():
        raise DataContractError("Site registry contains invalid park units or names")
    registry["park_unit"] = registry["park_unit"].astype(int)
    registry = registry.loc[~registry["park_unit"].isin(excluded_park_units)]
    if registry["park_unit"].duplicated().any():
        raise DataContractError("Site registry has duplicate park units")

    nightly = sky_frame.merge(
        alr_frame,
        on=["park_unit", "date_utc"],
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    unmatched = nightly["_merge"].ne("both")
    if unmatched.any() or len(nightly) != len(alr_frame):
        raise DataContractError(
            "Frozen Bortle-like and ALR panels do not have identical park-night keys"
        )
    nightly = nightly.drop(columns="_merge").merge(
        registry, on="park_unit", how="left", validate="many_to_one"
    )
    if nightly["park_name"].isna().any():
        missing_units = sorted(nightly.loc[nightly["park_name"].isna(), "park_unit"].unique())
        raise DataContractError(f"Spatiotemporal sites absent from registry: {missing_units}")

    dates_per_site = nightly.groupby("park_unit", observed=True)["date_utc"].nunique()
    if dates_per_site.nunique() != 1 or (
        len(nightly) != int(nightly["park_unit"].nunique() * nightly["date_utc"].nunique())
    ):
        raise DataContractError("Spatiotemporal panel must be rectangular by site/date")

    nightly["_bortle_non_class_9"] = nightly["bortle_observed_cont"].where(
        nightly["bortle_observed_class"].lt(9)
    )
    site_summary = (
        nightly.groupby(["park_unit", "park_name"], observed=True)
        .agg(
            bortle_median=("_bortle_non_class_9", "median"),
            bortle_non_class_9_n=("_bortle_non_class_9", "count"),
            alr_median=("alr_mean_all_sky_calibrated", "median"),
            alr_n=("alr_mean_all_sky_calibrated", "count"),
        )
        .reset_index()
        .sort_values(["bortle_median", "park_name", "park_unit"], kind="mergesort")
        .reset_index(drop=True)
    )
    missing_site_medians = site_summary["bortle_median"].isna()
    if missing_site_medians.any():
        missing_units = site_summary.loc[missing_site_medians, "park_unit"].tolist()
        raise DataContractError(
            "Figure 3 requires at least one finite Bortle-like observation with "
            f"class < 9 for every included park unit; missing units: {missing_units}"
        )
    site_summary["site_label"] = site_summary["park_name"].map(_figure_3_park_label)
    site_summary["site_order"] = np.arange(len(site_summary), dtype=int)
    nightly = nightly.merge(
        site_summary[["park_unit", "bortle_median", "site_order"]],
        on="park_unit",
        how="left",
        validate="many_to_one",
    )
    nightly["bortle_plot_cont"] = nightly["bortle_observed_cont"]
    class_9 = nightly["bortle_observed_class"].eq(9).fillna(False)
    nightly.loc[class_9, "bortle_plot_cont"] = nightly.loc[class_9, "bortle_median"]
    nightly = nightly.drop(columns="_bortle_non_class_9").sort_values(
        ["site_order", "date_utc"], kind="mergesort"
    )
    return nightly.reset_index(drop=True), site_summary


def plot_spatiotemporal_bortle_alr(config: AnalysisConfig) -> Path:
    """Materialize the exact original Figure 3 or rebuild its notebook layout."""
    figure_dir = config.output_path("figures_dir")
    figure_dir.mkdir(parents=True, exist_ok=True)
    output = figure_dir / "spatiotemporal_bortle_alr.png"

    archived = config.raw.get("figure3", {})
    archived_source = archived.get("archived_source")
    if archived_source:
        source = config.root / str(archived_source)
        if not source.is_file():
            raise DataContractError(f"Archived Figure 3 asset is missing: {source}")
        expected_sha256 = str(archived.get("sha256", "")).strip().lower()
        actual_sha256 = sha256_file(source)
        if not expected_sha256 or actual_sha256 != expected_sha256:
            raise DataContractError(
                "Archived Figure 3 checksum mismatch: "
                f"expected {expected_sha256 or '[not configured]'}, observed {actual_sha256}"
            )
        shutil.copyfile(source, output)
        return output

    sky = read_csv(
        config.input_path("sky_panel"),
        required_columns=[
            "park_unit",
            "date_utc",
            "bortle_observed_class",
            "bortle_observed_cont",
        ],
        usecols=[
            "park_unit",
            "date_utc",
            "bortle_observed_class",
            "bortle_observed_cont",
        ],
    )
    alr = read_csv(
        config.input_path("alr_panel"),
        required_columns=[
            "park_unit",
            "survey_date",
            "alr_mean_all_sky_calibrated",
        ],
        usecols=[
            "park_unit",
            "survey_date",
            "alr_mean_all_sky_calibrated",
        ],
    )
    sites = read_csv(
        config.input_path("site_locations"),
        required_columns=["park_unit", "park_name"],
        usecols=["park_unit", "park_name"],
    )
    nightly, summary = spatiotemporal_bortle_alr_data(
        sky,
        alr,
        sites,
        excluded_park_units=config.excluded_park_units,
    )
    expected_sites = int(config.benchmarks.get("environment_sites", len(summary))) - len(
        config.excluded_park_units
    )
    if len(summary) != expected_sites:
        raise DataContractError(
            f"Spatiotemporal figure expected {expected_sites} sites, observed {len(summary)}"
        )

    band_count = 8
    value_min = 1.0
    value_max = 9.0
    band_width = (value_max - value_min) / band_count
    color_map = mcolors.LinearSegmentedColormap.from_list(
        "custom_reds", ["#fee0d2", "#de2d26"]
    )
    colors = color_map(np.linspace(0.0, 1.0, band_count))

    fig, axes = plt.subplots(
        len(summary),
        1,
        figsize=ORIGINAL_FIGURE_3_SIZE_IN,
        sharex=True,
        sharey=True,
    )
    axes = np.atleast_1d(axes).flatten()

    alr_max = float(nightly["alr_mean_all_sky_calibrated"].max()) * 1.05
    if not np.isfinite(alr_max) or alr_max <= 0.0:
        raise DataContractError("ALR overlay requires at least one positive value")

    for ax, site in zip(axes, summary.itertuples(index=False), strict=True):
        site_data = nightly.loc[nightly["park_unit"].eq(site.park_unit)].sort_values("date_utc")
        dates = site_data["date_utc"].to_numpy()
        bortle_values = site_data["bortle_plot_cont"].to_numpy(dtype=float)
        alr_values = site_data["alr_mean_all_sky_calibrated"].to_numpy(dtype=float)
        normalized_bortle = bortle_values - value_min

        for band_index in range(band_count):
            lower = band_index * band_width
            band_height = np.clip(
                normalized_bortle - lower,
                0.0,
                band_width,
            )
            ax.fill_between(
                dates,
                0.0,
                band_height,
                color=colors[band_index],
                alpha=1.0,
            )
        ax.set_ylim(0.0, band_width)
        ax.set_yticks([])
        ax.spines[["top", "right", "left", "bottom"]].set_visible(False)

        alr_ax = ax.twinx()
        alr_ax.plot(
            dates,
            alr_values,
            color="black",
            linewidth=1.2,
            alpha=0.7,
        )
        alr_ax.set_ylim(0.0, alr_max)
        alr_ax.set_yticks([])
        alr_ax.spines[["top", "right", "left", "bottom"]].set_visible(False)

        ax.text(
            -0.02,
            0.5,
            site.site_label,
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            clip_on=False,
            fontsize=9,
            fontweight="bold",
        )
        ax.text(
            -0.02,
            0.30,
            f"ALR: {site.alr_median:.2f}",
            transform=ax.transAxes,
            ha="right",
            va="top",
            clip_on=False,
            fontsize=8,
            color="black",
        )
        ax.text(
            -0.07,
            0.30,
            f"Bortle: {site.bortle_median:.2f} | ",
            transform=ax.transAxes,
            ha="right",
            va="top",
            clip_on=False,
            fontsize=8,
            color="#de2d26",
            fontweight="bold",
        )

    axes[-1].spines["bottom"].set_visible(True)
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    axes[-1].xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    axes[-1].tick_params(axis="x", rotation=0)
    plt.setp(axes[-1].get_xticklabels(), fontweight="bold")

    fig.suptitle(
        "Anthropogenic Light Ratio and Bortle Dark Sky Index by Park Unit",
        y=0.92,
        fontsize=14,
        fontweight="bold",
    )
    fig.text(
        0.5,
        0.90,
        "(Darker Color = Brighter Sky | Black Line = ALR All Sky)",
        ha="center",
        fontsize=10,
        fontweight="light",
    )

    legend_handles: list[Patch | Line2D] = []
    for band_index in range(band_count):
        lower = int(value_min + band_index * band_width)
        upper = int(value_min + (band_index + 1) * band_width)
        legend_handles.append(Patch(color=colors[band_index], label=f"{lower}–{upper}"))
    legend_handles.append(
        Line2D(
            [],
            [],
            color="black",
            linewidth=1.5,
            alpha=0.8,
            label="ALR (All Sky)",
        )
    )
    fig.legend(
        handles=legend_handles,
        loc="lower center",
        ncol=band_count + 1,
        title="Bortle Class Bands & Overlays",
        title_fontproperties={"weight": "bold"},
        frameon=False,
        bbox_to_anchor=(0.5, 0.06),
    )
    fig.subplots_adjust(
        left=0.28,
        right=0.95,
        bottom=0.10,
        top=0.88,
        hspace=0,
    )
    fig.savefig(
        output,
        dpi=PUBLICATION_DPI,
        bbox_inches="tight",
    )
    plt.close(fig)
    return output


def plot_bortle_validation_correlations(
    config: AnalysisConfig, validation_results: pd.DataFrame | None = None
) -> Path:
    """Plot the two reproducible matched-record correlation diagnostics."""
    frame = read_csv(
        config.input_path("validation_matches"),
        required_columns=[PROXY_COLUMN, *TARGET_COLUMNS],
        usecols=[PROXY_COLUMN, *TARGET_COLUMNS],
        low_memory=False,
    )
    calculated = compute_validation_correlations(frame).set_index("target")
    if validation_results is not None:
        supplied = validation_results.set_index("target")
        for target in TARGET_COLUMNS:
            if target not in supplied.index:
                raise DataContractError(f"Validation result is missing target {target}")
            for column in ["n", "pearson_r", "p_value_two_sided"]:
                if not np.isclose(
                    float(calculated.loc[target, column]),
                    float(supplied.loc[target, column]),
                    rtol=0.0,
                    atol=1e-12,
                ):
                    raise DataContractError(
                        f"Validation figure statistic differs for {target}/{column}"
                    )

    specifications = [
        (
            "sqmreading",
            "Sky Quality Meter reading\n(mag arcsec$^{-2}$)",
            "A",
            "#d73027",
        ),
        ("limitingmag", "Reported limiting magnitude", "B", "#4575b4"),
    ]
    figure_dir = config.output_path("figures_dir")
    figure_dir.mkdir(parents=True, exist_ok=True)
    output = figure_dir / "bortle_proxy_validation_correlations.png"
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.6), constrained_layout=True)
    for ax, (target, y_label, panel_label, color) in zip(axes, specifications, strict=True):
        pairs = validation_pairs(frame, target)
        statistic = calculated.loc[target]
        ax.scatter(
            pairs["proxy"],
            pairs["target"],
            s=46,
            color=color,
            edgecolor="white",
            linewidth=0.7,
            alpha=0.78,
            zorder=2,
        )
        coefficients = np.polyfit(
            pairs["proxy"].to_numpy(dtype=float),
            pairs["target"].to_numpy(dtype=float),
            deg=1,
        )
        x_line = np.linspace(float(pairs["proxy"].min()), float(pairs["proxy"].max()), 100)
        ax.plot(x_line, np.polyval(coefficients, x_line), color=color, linewidth=2)
        ax.set_xlim(0.8, 9.2)
        ax.set_xticks(np.arange(1, 10))
        ax.set_xlabel("Bortle-like index (higher = brighter/poorer viewing)")
        ax.set_ylabel(y_label)
        ax.set_title(
            (
                f"n = {int(statistic['n'])}; "
                f"Pearson r = {float(statistic['pearson_r']):.3f}; "
                f"two-sided p = {float(statistic['p_value_two_sided']):.3f}"
            ),
            fontsize=11,
        )
        ax.grid(linestyle="--", alpha=0.3)
        ax.text(
            0.04,
            0.96,
            panel_label,
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=16,
            fontweight="bold",
        )
    fig.suptitle(
        "Descriptive matched-record checks of the Bortle-like index",
        fontsize=15,
        fontweight="bold",
    )
    fig.supxlabel(
        "Correlations are descriptive; they do not establish independent validation "
        "or correct index measurement error.",
        fontsize=9,
        color="#4d4d4d",
    )
    fig.savefig(
        output,
        dpi=300,
        bbox_inches="tight",
        metadata=FIGURE_METADATA,
    )
    plt.close(fig)
    return output
