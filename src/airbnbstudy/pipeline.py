"""Local-file research runs with frozen city selection and auditable outputs."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import yaml

from .artifacts import atomic_file, run_output, write_csv, write_json
from .audit import audit_city
from .choice import choice_summary
from .config import load_analysis, load_cities, source_path
from .descriptive import balance, distributions, group_shares, sample_flows
from .econometrics import adjust_core_family, estimates, quantile_sensitivity
from .ingest import file_sha256
from .matching import overlap_weights
from .ml import predict_models
from .sample import KEY, main_sample
from .transform import build_tables

AUDIT_TABLES = (
    "quality_report.csv", "audit_summary.csv", "sample_flow.csv",
    "outcome_availability.csv", "stratum_overlap.csv",
)
PRIVATE_COLUMNS = {
    "listing_id", "host_id", "review_id", "review_key", "reviewer_id", "reviewer_name",
    "host_name", "comments", "text", "listing_url", "host_url", "latitude", "longitude",
}


def _audit_records(root: Path) -> dict:
    return json.loads((root / "reports/shared/source_manifest.json").read_text(encoding="utf-8"))


def select_cities(root: Path) -> Path:
    """Write a reviewable decision worksheet. Approval is a separate research decision."""
    shared = root / "reports/shared"
    sources = _audit_records(root) if (shared / "source_manifest.json").is_file() else {}
    manifest = load_cities(root)
    summary_path = shared / "audit_summary.csv"
    summary = pd.read_csv(summary_path).set_index("city") if summary_path.is_file() else pd.DataFrame()
    analysis_sha = file_sha256(root / "config/analysis.yml")
    lines = [
        "# E0 城市候选工作表", "",
        "每个结果须满足 S/P 各自的有效房源数、不同房东数、观察率及精确片区共同支持。",
        "主城、次城及替补市场在核对候选结果后由研究成员共同冻结。", "",
        "| 城市 | 计划角色 | 快照 | 主样本 S / P | 可行结果 | Listings SHA-256 |",
        "|---|---|---|---:|---|---|",
    ]
    for city, meta in manifest.items():
        record = sources.get(city)
        if not record or record["analysis_sha256"] != analysis_sha or city not in summary.index:
            n, outcomes, sha = "—", "待审计或需按当前配置重审", "—"
        else:
            n = f"{int(summary.loc[city, 'listings_main_S']):,} / {int(summary.loc[city, 'listings_main_P']):,}"
            outcomes = ", ".join(record["approved_outcome_candidates"]) or "描述统计"
            sha = record["listings"]["sha256"]
        lines.append(f"| {city} | {meta.get('tier', 'core')} | {meta['snapshot_date']} | {n} | {outcomes} | {sha} |")
    lines += ["", f"分析配置 SHA-256：{analysis_sha}。"]
    worksheet = shared / "city_selection_candidates.md"
    with atomic_file(worksheet) as temporary:
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return worksheet


def _approved_sources(root: Path, cities: list[str] | None, reviews: bool) -> dict:
    approved_file = root / "config/approved_cities.yml"
    approval = yaml.safe_load(approved_file.read_text(encoding="utf-8"))["cities"]
    if not approval:
        raise ValueError(f"No frozen E0 cities in {approved_file}; audit listings and review city candidates")
    roles = [entry["role"] for entry in approval.values()]
    if roles.count("primary") != 1 or set(roles) - {"primary", "secondary"}:
        raise ValueError("Frozen selection needs one primary city and any number of secondary cities")
    selection = sorted(set(cities or approval))
    manifests = load_cities(root)
    if unknown := set(selection) - set(approval):
        raise ValueError(f"Cities not frozen in E0 approval: {sorted(unknown)}")
    sources = {}
    paths = {}
    for city in selection:
        paths[city] = {}
        for kind in (["listings", "reviews"] if reviews else ["listings"]):
            path = source_path(root, city, kind, manifests)
            if not path.is_file():
                raise FileNotFoundError(f"Missing official local file: {path}")
            paths[city][kind] = path
    e0 = _audit_records(root)
    analysis_sha = file_sha256(root / "config/analysis.yml")
    for city in selection:
        source = e0.get(city)
        frozen = approval[city]
        meta = manifests[city]
        if (not source or source.get("analysis_sha256") != analysis_sha
                or frozen.get("analysis_sha256") != analysis_sha):
            raise ValueError(f"Missing, stale, or unapproved E0 analysis config for {city}")
        if source.get("missing_core_fields") or not source["approved_outcome_candidates"]:
            raise ValueError(f"{city} failed E0 inference gates; see audit reports")
        selected_outcomes = frozen.get("outcomes")
        if (not isinstance(selected_outcomes, list) or not selected_outcomes
                or set(selected_outcomes) - set(source["approved_outcome_candidates"])):
            raise ValueError(f"{city} needs a nonempty frozen subset of E0 candidate outcomes")
        files = {}
        for kind, path in paths[city].items():
            record = source.get(kind, {})
            observed_sha = file_sha256(path)
            if (record.get("sha256") != observed_sha
                    or record.get("snapshot_date") != meta["snapshot_date"]
                    or record.get("url") != meta["files"][kind]
                    or frozen.get(f"{kind}_sha256") != observed_sha):
                raise ValueError(f"Local file, E0 manifest and frozen {kind} hash disagree: {path}")
            files[kind] = record
        sources[city] = {
            **files, "approved_outcomes": [item if item != "price" else "price_local"
                                          for item in selected_outcomes],
            "role": frozen["role"], "currency": meta["currency"],
        }
    return sources


def _provenance(root: Path, sources: dict, config: dict, options: dict) -> dict:
    code = Path(__file__).parent
    code_hash = hashlib.sha256(
        "".join(file_sha256(path) for path in sorted(code.glob("*.py"))).encode()
    ).hexdigest()
    config_hash = {name: file_sha256(root / "config" / name)
                   for name in ("cities.yml", "analysis.yml", "approved_cities.yml")}
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, text=True,
                         capture_output=True, check=False) if shutil.which("git") else None
    packages = ["pandas", "statsmodels", "scikit-learn", "numpy", "scipy", "duckdb", "pyarrow",
                "matplotlib", "airbnb-host-comparison"]
    package_version = {name: version(name) for name in packages}
    audit_hashes = {name: file_sha256(root / "reports/shared" / name) for name in AUDIT_TABLES}
    metadata = {"sources": sources, "config_sha256": config_hash, "code_sha256": code_hash,
                "git_commit": git.stdout.strip() if git is not None and git.returncode == 0 else None,
                "uv_lock_sha256": file_sha256(root / "uv.lock") if (root / "uv.lock").is_file() else None,
                "python": sys.version.split()[0], "packages": package_version,
                "seed": config["random_seed"], "options": options, "e0_sha256": audit_hashes}
    # A report-only commit changes the Git label, while the versioned analytic inputs are identical.
    fingerprint = {key: value for key, value in metadata.items() if key != "git_commit"}
    run_id = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()[:20]
    synthetic = options["synthetic"]
    source_label = "SYNTHETIC · software test fixture" if synthetic else "Inside Airbnb · CC BY 4.0"
    return {**metadata, "run_id": run_id, "source_label": source_label,
            "dataset_kind": "synthetic" if synthetic else "official_local"}


def _inventory(output: Path) -> dict:
    return {str(file.relative_to(output)): file_sha256(file)
            for file in sorted(output.rglob("*")) if file.is_file() and file.name not in
            ("run_manifest.json", "qa.json")}


def _scan_privacy(path: Path) -> None:
    forbidden = {".gz", ".parquet", ".duckdb", ".joblib", ".pkl", ".zip", ".xlsx"}
    for file in path.rglob("*"):
        if not file.is_file():
            continue
        if file.suffix in forbidden or "_private" in file.name:
            raise ValueError(f"Private file in aggregate reports: {file}")
        if file.suffix == ".csv":
            fields = set(pd.read_csv(file, nrows=0).columns)
            if fields & PRIVATE_COLUMNS:
                raise ValueError(f"Private columns in aggregate output {file}: {fields & PRIVATE_COLUMNS}")


def _model_tables(main, city, source, config, private, output, manifest):
    from .visualization import balance_plot, propensity_plot

    first, sample = estimates(main, set(source["approved_outcomes"]), config)
    matched_weights = pd.Series(dtype=float)
    match_problem = ""
    try:
        match = overlap_weights(main, config)
        for key in ("flow", "diagnostics", "pre", "post", "supported_pre", "attrition"):
            name = "balance_post.csv" if key == "post" else f"overlap_{key}.csv"
            write_csv(output / name, match[key])
        scores = main.loc[match["propensity"].index, [*KEY, "host_scale"]].assign(
            propensity=match["propensity"], weight=match["weights"]
        )
        scores.to_parquet(private / "propensity_private.parquet", index=False)
        source_label = f"{manifest['source_label']} · {city} · {source['listings']['snapshot_date']}"
        propensity_plot(scores, output / "propensity.png", source_label)
        balance_plot(match["pre"], match["post"], output / "balance_post.png", source_label)
        if match["passed"]:
            matched_weights = match["weights"]
        else:
            match_problem = "Overlap balance or effective sample size did not meet frozen targets"
    except ValueError as error:
        match_problem = str(error)
    if match_problem:
        write_json(output / "matching_failure.json", {"status": "failed", "reason": match_problem})
    second, weighted_sample = estimates(main, set(source["approved_outcomes"]), config, matched_weights)
    if match_problem:
        second["error"] = match_problem
    samples = pd.concat([sample, weighted_sample], ignore_index=True).drop_duplicates()
    if not samples.empty:
        samples.to_parquet(private / "model_samples_private.parquet", index=False)
    return pd.concat([first, second], ignore_index=True).assign(
        city=city, snapshot_date=source["listings"]["snapshot_date"], currency=source["currency"],
        run_id=manifest["run_id"], dataset_kind=manifest["dataset_kind"],
    )


@contextmanager
def _study_outputs(root: Path, destination: Path, private: Path, recompute: bool):
    if not recompute:
        with run_output(destination) as reports, run_output(private) as data:
            yield reports, data
        return
    (root / "data/interim").mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root / "data/interim", prefix=".qa-") as directory:
        scratch = Path(directory)
        reports, data = scratch / "reports", scratch / "private"
        reports.mkdir()
        data.mkdir()
        yield reports, data
        for expected, generated in ((destination, reports), (private, data)):
            saved = json.loads((expected / "run_manifest.json").read_text(encoding="utf-8"))
            inventory = _inventory(generated)
            if set(inventory) != set(saved["artifacts"]):
                raise ValueError(f"Recomputed artifact inventory differs for {expected}")
            different = [name for name, sha in saved["artifacts"].items() if inventory[name] != sha]
            if different:
                raise ValueError(f"Recomputed artifact hashes differ for {expected}: {different}")


def run_study(root: Path, cities: list[str] | None, *, reviews: bool = False,
              ml: bool = False, choice: bool = False, synthetic: bool = False,
              quantile: bool = False, recompute_id: str | None = None) -> Path:
    from .visualization import audit_figures, balance_plot, market_share

    config = load_analysis(root)
    metadata = load_cities(root)
    sources = _approved_sources(root, cities, reviews)
    dataset_kinds = {metadata[city].get("dataset_kind", "official") for city in sources}
    if dataset_kinds != ({"synthetic"} if synthetic else {"official"}):
        raise ValueError("Synthetic runs require --synthetic and synthetic city metadata")
    manifest = _provenance(root, sources, config, {
        "reviews": reviews, "ml": ml, "choice": choice, "synthetic": synthetic,
        "quantile": quantile,
    })
    run_id = manifest["run_id"]
    destination = root / "reports/runs" / run_id
    private_destination = root / "data/processed" / run_id
    if recompute_id is not None and recompute_id != run_id:
        raise ValueError("Run provenance has changed; restore original source, config, code and environment")
    if (destination / "run_manifest.json").is_file():
        verify_run(root, run_id)
        if recompute_id is None:
            return destination

    mains, coefficients = {}, []
    with _study_outputs(root, destination, private_destination, recompute_id is not None) as (output, private):
        (output / "figures").mkdir()
        for name in AUDIT_TABLES:
            source = root / "reports/shared" / name
            table = pd.read_csv(source)
            write_csv(output / "e0" / name, table.loc[table.city.isin(sources)])
        write_json(output / "e0/source_manifest.json", sources)
        e0_counts = pd.read_csv(output / "e0/audit_summary.csv")
        audit_figures(pd.read_csv(output / "e0/quality_report.csv"), e0_counts, output / "figures",
                      manifest["source_label"])
        for city, source in sources.items():
            city_out, city_private = output / city, private / city
            city_out.mkdir()
            listings = build_tables(
                root / source["listings"]["file"],
                root / source["reviews"]["file"] if reviews else None,
                city_private, city, metadata[city], config,
            )
            assert len(listings) == int(e0_counts.set_index("city").loc[city, "listings_source_rows"])
            main = main_sample(listings, config)
            mains[city] = main
            source_label = f"{manifest['source_label']} · {city} · {source['listings']['snapshot_date']}"
            shares = group_shares(listings)
            pre = balance(main)
            share_tables = pd.concat([shares.assign(sample="full"), group_shares(main).assign(sample="main")])
            write_csv(city_out / "host_listing_shares.csv", share_tables)
            write_csv(city_out / "model_sample_flow.csv", sample_flows(listings, config))
            write_csv(city_out / "balance_pre.csv", pre)
            write_csv(city_out / "distributions.csv", distributions(main))
            market_share(shares, city_out / "host_listing_shares.png", source_label)
            balance_plot(pre, None, city_out / "balance_pre.png", source_label)
            coefficients.append(_model_tables(main, city, source, config, city_private, city_out, manifest))
            if quantile and "price_local" in source["approved_outcomes"]:
                quantiles = quantile_sensitivity(main, config).assign(
                    city=city, snapshot_date=source["listings"]["snapshot_date"],
                    currency=source["currency"], run_id=run_id,
                )
                write_csv(city_out / "price_quantiles.csv", quantiles)
            if choice:
                write_csv(city_out / "choice_scenarios.csv", choice_summary(main))

        results = pd.concat(coefficients, ignore_index=True)
        adjust_core_family(results, config)
        for field in ("coef_P", "se_P", "ci_low", "ci_high", "p_value", "error", "display_coef_P",
                      "display_ci_low", "display_ci_high", "display_unit"):
            if field not in results:
                results[field] = None
        write_csv(output / "coefficients.csv", results)
        write_json(output / "model_failures.json", {
            "failures": json.loads(results.loc[results.status.eq("failed")].to_json(orient="records"))
        })
        if ml:
            ml_results, folds = predict_models(mains, config)
            write_csv(output / "ml_metrics.csv", ml_results)
            if not folds.empty:
                folds.to_parquet(private / "ml_folds_private.parquet", index=False)
        from .report import build_reports

        build_reports(output, results, manifest, config)
        _scan_privacy(output)
        write_json(private / "run_manifest.json", {**manifest, "artifacts": _inventory(private)})
        write_json(output / "run_manifest.json", {**manifest, "artifacts": _inventory(output)})
    return destination


def verify_run(root: Path, run_id: str, *, recompute: bool = False) -> Path:
    if not re.fullmatch(r"[a-f0-9]{20}", run_id):
        raise ValueError("Run ID must contain 20 hex characters")
    outputs = root / "reports/runs" / run_id
    private = root / "data/processed" / run_id
    artifact_count = 0
    for folder in (outputs, private):
        manifest = json.loads((folder / "run_manifest.json").read_text(encoding="utf-8"))
        if manifest["run_id"] != run_id:
            raise ValueError(f"Mismatched run ID in {folder}")
        for name, expected in manifest["artifacts"].items():
            if file_sha256(folder / name) != expected:
                raise ValueError(f"Artifact hash changed: {folder / name}")
        artifact_count += len(manifest["artifacts"])
    for city in manifest["sources"].values():
        for kind in ("listings", "reviews"):
            if kind in city and file_sha256(root / city[kind]["file"]) != city[kind]["sha256"]:
                raise ValueError(f"Source hash changed: {city[kind]['file']}")
    _scan_privacy(outputs)
    if recompute:
        run_study(root, list(manifest["sources"]), **manifest["options"], recompute_id=run_id)
    report = outputs / "qa.json"
    if not recompute and report.is_file() and json.loads(report.read_text()).get("recomputed"):
        return report
    write_json(report, {"run_id": run_id, "status": "verified", "artifacts_verified": artifact_count,
                        "dataset_kind": manifest["dataset_kind"], "recomputed": recompute})
    return report


def audit_core(root: Path, *, review_language: bool = False) -> list[Path]:
    """Audit all configured core markets, recording each missing or failed input."""
    paths, failures = [], []
    for city, meta in load_cities(root).items():
        if meta.get("tier") != "core":
            continue
        try:
            paths.extend(audit_city(city, root=root, review_language=review_language))
        except (ValueError, OSError) as error:
            failures.append(f"{city}: {error}")
    if failures:
        raise ValueError("\n".join(failures))
    return paths
