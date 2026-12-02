"""M3 calendar-feature forecast experiment with delayed archived labels.

Selection is locked on 2025 before new 2026 holdout acquisition. No live forecast.
"""

from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.caiso_pipeline import TZ, expected_index, sha256
from src.market_value import summarize_periods
from src.m2_analysis import load_built

FEATURES = ("doy_sin", "doy_cos", "dow_sin", "dow_cos", "is_weekend", "delivery_hours")
BASELINES = ("last_available", "weekly_persistence", "trailing_7", "weekday_seasonal")
PROTOCOL = {
    "target": "SP15 solar export-only daily capture price ($/MWh)",
    "issue": "08:00 America/Los_Angeles on D-1", "label_cutoff_days": 3,
    "validation_start": "2025-04-01", "validation_end_exclusive": "2026-01-01",
    "test_start": "2026-01-01", "test_end_exclusive": "2026-04-01",
    "features": list(FEATURES), "candidate_ridge_alphas": [1,10,100],
    "candidate_forest_depths": [3,6], "forest_trees": 100, "forest_min_leaf": 7,
    "random_seed": 2025, "material_mae_reduction_pct": 5,
    "required_validation_month_wins": 6, "bootstrap_block_days": 7,
    "bootstrap_repetitions": 2000,
    "vintage_status": "calendar exogenous features known; archived label readiness/revisions unverified",
}
LABELS = {"last_available":"Latest eligible capture", "weekly_persistence":"Seven-day persistence",
          "trailing_7":"Trailing-seven mean", "weekday_seasonal":"Same-weekday mean",
          "ridge":"Ridge regression", "random_forest":"Random forest"}
RUN = "m3_2025_2026"


def issuance_and_cutoff(day):
    day = pd.Timestamp(day).normalize()
    if day.tz is not None:
        raise ValueError("Delivery dates must be timezone-naive local calendar dates")
    issued = (day - pd.DateOffset(days=1) + pd.Timedelta(hours=8)).tz_localize(TZ)
    cutoff = day - pd.DateOffset(days=3)
    return issued, cutoff


def calendar_features(index):
    index = pd.DatetimeIndex(index)
    if index.tz is not None:
        raise ValueError("Calendar feature dates must be local date labels")
    days_in_year = np.array([366 if pd.Timestamp(year=d.year,month=12,day=31).dayofyear==366 else 365 for d in index])
    frame = pd.DataFrame(index=index)
    angle = 2*np.pi*(index.dayofyear-1)/days_in_year
    weekday = 2*np.pi*index.dayofweek/7
    frame["doy_sin"], frame["doy_cos"] = np.sin(angle), np.cos(angle)
    frame["dow_sin"], frame["dow_cos"] = np.sin(weekday), np.cos(weekday)
    frame["is_weekend"] = (index.dayofweek>=5).astype(int)
    frame["delivery_hours"] = [len(expected_index(d.strftime("%Y-%m-%d"),(d+pd.DateOffset(days=1)).strftime("%Y-%m-%d"),"h")) for d in index]
    return frame


def daily_outcomes(hourly):
    outcomes = summarize_periods(hourly,"daily")
    outcomes = outcomes.loc[outcomes.technology.eq("solar")].copy()
    outcomes.index = pd.to_datetime(outcomes.period)
    frame = outcomes[["export_capture_price","export_mwh"]].rename(columns={"export_capture_price":"actual","export_mwh":"actual_export_mwh"})
    frame["actual_has_negative_prices"] = hourly.lmp_usd_per_mwh.lt(0).groupby(hourly.index.tz_convert(TZ).strftime("%Y-%m-%d")).any().reindex(outcomes.period).to_numpy()
    frame["flat_price"] = hourly.lmp_usd_per_mwh.groupby(hourly.index.tz_convert(TZ).strftime("%Y-%m-%d")).mean().reindex(outcomes.period).to_numpy()
    if "load_mw" in hourly:
        frame["actual_load_mw"] = hourly.load_mw.groupby(hourly.index.tz_convert(TZ).strftime("%Y-%m-%d")).agg(lambda s:s.mean() if s.notna().all() else np.nan).reindex(outcomes.period).to_numpy()
    else:
        frame["actual_load_mw"] = np.nan
    return frame.join(calendar_features(frame.index))


def feature_candidates(frame):
    """Build auditable candidates on a complete calendar grid, never shifted rows."""
    index = pd.date_range(frame.index.min(), frame.index.max(), freq="D")
    result = frame.reindex(index).copy()
    for source, name in [("actual","capture_lag3"),("flat_price","price_lag3"),("actual_export_mwh","solar_mwh_lag3"),("actual_load_mw","load_lag3")]:
        result[name] = result[source].shift(3)
    result["capture_mean7_lag3"] = result.actual.shift(3).rolling(7,min_periods=7).mean()
    return result


def feature_audit():
    rows=[{"feature":name,"primary_model":"accepted","availability":"deterministic before issuance","event_boundary":"target-date calendar","reason":"No actual outcome or revised source value"} for name in FEATURES]
    for name in ["capture_lag3","price_lag3","solar_mwh_lag3","load_lag3","capture_mean7_lag3"]:
        rows.append({"feature":name,"primary_model":"rejected","availability":"historical publication vintage unverified","event_boundary":"D-3 or earlier only","reason":"Event-time delay alone cannot certify publication-time availability"})
    for name in ["actual","actual_export_mwh","actual_load_mw","actual_has_negative_prices"]:
        rows.append({"feature":name,"primary_model":"rejected","availability":"after issuance","event_boundary":"delivery-date actual","reason":"Outcome or retrospective diagnostic only"})
    return pd.DataFrame(rows)


def checked_matrix(frame, columns=FEATURES):
    if tuple(columns) != FEATURES:
        raise ValueError("Only the audited calendar feature whitelist is allowed")
    values=frame.loc[:,list(columns)].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Missing/nonfinite calendar features")
    return values


def make_estimator(config):
    if config["family"]=="ridge":
        return make_pipeline(StandardScaler(),Ridge(alpha=config["alpha"]))
    if config["family"]=="random_forest":
        return RandomForestRegressor(n_estimators=100,max_depth=config["depth"],min_samples_leaf=7,random_state=2025,n_jobs=1)
    raise ValueError("Unknown estimator family")


def baseline_values(history, day):
    history=history.dropna()
    if history.empty: raise ValueError("Baseline has no eligible historical labels")
    latest=float(history.iloc[-1])
    weekly_day=pd.Timestamp(day)-pd.DateOffset(days=7)
    weekly=history.get(weekly_day,np.nan)
    weekdays=history.loc[history.index.dayofweek==pd.Timestamp(day).dayofweek].tail(8)
    return {"last_available":latest,"weekly_persistence":float(weekly) if pd.notna(weekly) else latest,
            "trailing_7":float(history.tail(7).mean()),"weekday_seasonal":float(weekdays.mean()) if len(weekdays) else float(history.tail(7).mean())}


def walk_forward(frame, dates, configurations, min_training=60):
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError("Require unique chronological daily dates")
    rows=[]
    for day in pd.DatetimeIndex(dates):
        issued,cutoff=issuance_and_cutoff(day)
        train=frame.loc[(frame.index<=cutoff) & frame.actual.notna()]
        if len(train)<min_training: raise ValueError("Insufficient eligible training labels")
        x_train=checked_matrix(train)
        x_test=checked_matrix(frame.loc[[day]])
        base=baseline_values(train.actual,day)
        assert (train.index.max()+pd.DateOffset(days=1)).tz_localize(TZ)<issued
        for name,config in configurations.items():
            if config["family"]=="baseline":
                predicted=base[name]
            else:
                estimator=make_estimator(config)
                estimator.fit(x_train,train.actual.to_numpy())
                predicted=float(estimator.predict(x_test)[0])
            rows.append({"delivery_date":day.strftime("%Y-%m-%d"),"issued_at":issued.isoformat(),
                         "model":name,"prediction":predicted,"actual":frame.loc[day,"actual"],
                         "training_cutoff":cutoff.strftime("%Y-%m-%d"),
                         "last_training_label":train.index.max().strftime("%Y-%m-%d"),"n_train":len(train)})
    return pd.DataFrame(rows)


def score_table(predictions, group_columns=("model",)):
    rows=[]
    for key,frame in predictions.groupby(list(group_columns),dropna=False):
        if not isinstance(key,tuple):key=(key,)
        valid=np.isfinite(frame.actual) & np.isfinite(frame.prediction)
        errors=(frame.loc[valid,"prediction"]-frame.loc[valid,"actual"]).to_numpy()
        rows.append({**dict(zip(group_columns,key)),"n":len(errors),
                     "mae":float(np.abs(errors).mean()) if len(errors) else np.nan,
                     "rmse":float(np.sqrt(np.mean(errors**2))) if len(errors) else np.nan,
                     "bias":float(errors.mean()) if len(errors) else np.nan})
    return pd.DataFrame(rows)


def candidates():
    configs={name:{"family":"baseline"} for name in BASELINES}
    configs.update({f"ridge_a{alpha}":{"family":"ridge","alpha":alpha} for alpha in [1,10,100]})
    configs.update({f"forest_d{depth}":{"family":"random_forest","depth":depth} for depth in [3,6]})
    return configs


def verify_lock(lock,root):
    body={k:v for k,v in lock.items() if k!="lock_sha256"}
    if sha256(json.dumps(body,sort_keys=True).encode())!=lock["lock_sha256"]:
        raise ValueError("Selection lock was modified")
    if lock["protocol"]!=PROTOCOL or lock["forecast_code_sha256"]!=sha256(Path(__file__).read_bytes()):
        raise ValueError("Locked forecast specification/code changed; do not silently retune after seeing test data")
    folder=root/"data/processed"/RUN
    for name,digest in lock["validation_outputs"].items():
        if sha256((folder/name).read_bytes())!=digest:raise ValueError("Locked validation outputs changed")


def select_models(root):
    folder=root/"data/processed"/RUN
    folder.mkdir(parents=True,exist_ok=True)
    lock_path=folder/"selection_lock.json"
    if lock_path.exists():
        lock=json.loads(lock_path.read_text());verify_lock(lock,root)
        print("Reusing locked 2025 selection",lock["lock_sha256"][:16],flush=True)
        return lock
    if list((root/"data/raw/caiso/fuel").glob("2026-0[123]-*.csv")):
        raise ValueError("New holdout data already exist before the first lock; cannot claim pristine acquisition order")
    hourly,_,base=load_built(root)
    frame=feature_candidates(daily_outcomes(hourly))
    frame.to_csv(folder/"validation_features.csv",index_label="delivery_date")
    feature_audit().to_csv(folder/"feature_audit.csv",index=False)
    dates=pd.date_range(PROTOCOL["validation_start"],PROTOCOL["validation_end_exclusive"],inclusive="left")
    print("Expanding-window 2025 validation: nine fixed candidates, 275 delivery days...",flush=True)
    predictions=walk_forward(frame,dates,candidates())
    predictions.to_csv(folder/"validation_candidates.csv",index=False)
    scores=score_table(predictions).sort_values(["mae","model"])
    scores.to_csv(folder/"selection_scores.csv",index=False)
    ridge=scores.loc[scores.model.str.startswith("ridge_")].iloc[0].model
    forest=scores.loc[scores.model.str.startswith("forest_")].iloc[0].model
    baseline=scores.loc[scores.model.isin(BASELINES)].iloc[0].model
    selected_ml="ridge" if float(scores.loc[scores.model.eq(ridge),"mae"].iloc[0])<=float(scores.loc[scores.model.eq(forest),"mae"].iloc[0]) else "random_forest"
    outputs=["validation_features.csv","feature_audit.csv","validation_candidates.csv","selection_scores.csv"]
    lock={"protocol":PROTOCOL,"m2_analysis_id":base["analysis_id"],"forecast_code_sha256":sha256(Path(__file__).read_bytes()),
          "candidate_configurations":candidates(),"ridge_candidate":ridge,"forest_candidate":forest,
          "selected_baseline":baseline,"selected_ml":selected_ml,
          "locked_at_utc":datetime.now(timezone.utc).isoformat(),
          "validation_outputs":{name:sha256((folder/name).read_bytes()) for name in outputs}}
    lock["lock_sha256"]=sha256(json.dumps(lock,sort_keys=True).encode())
    lock_path.write_text(json.dumps(lock,indent=2)+"\n")
    print("Selection locked BEFORE holdout download:",baseline,selected_ml,ridge,forest,flush=True)
    return lock


def canonical_validation(folder,lock):
    frame=pd.read_csv(folder/"validation_candidates.csv")
    chosen=list(BASELINES)+[lock["ridge_candidate"],lock["forest_candidate"]]
    frame=frame.loc[frame.model.isin(chosen)].copy()
    frame["model"]=frame.model.replace({lock["ridge_candidate"]:"ridge",lock["forest_candidate"]:"random_forest"})
    return frame


def paired_bootstrap(predictions,baseline,model,repetitions=2000,block_days=7):
    wide=predictions.pivot(index="delivery_date",columns="model",values="prediction")
    actual=predictions.groupby("delivery_date").actual.first()
    difference=(wide[baseline]-actual).abs()-(wide[model]-actual).abs()
    values=difference.to_numpy();rng=np.random.default_rng(2025);means=[]
    if not np.isfinite(values).any():raise ValueError("No paired outcomes")
    for _ in range(repetitions):
        starts=rng.integers(0,len(values),size=int(np.ceil(len(values)/block_days)))
        indices=np.concatenate([(start+np.arange(block_days))%len(values) for start in starts])[:len(values)]
        means.append(float(np.nanmean(values[indices])))
    return {"mean_mae_reduction_usd_per_mwh":float(np.nanmean(values)),
            "ci95_low":float(np.quantile(means,.025)),"ci95_high":float(np.quantile(means,.975)),
            "block_days":block_days,"repetitions":repetitions}


def run_test(root):
    folder=root/"data/processed"/RUN
    lock=json.loads((folder/"selection_lock.json").read_text());verify_lock(lock,root)
    historical,_,base=load_built(root)
    if base["analysis_id"]!=lock["m2_analysis_id"]:raise ValueError("2025 selection input version changed")
    holdout_folder=root/"data/processed/2026-01-01_2026-04-01"
    metadata=json.loads((holdout_folder/"manifest.json").read_text())
    if sha256((holdout_folder/"hourly.parquet").read_bytes())!=metadata["hourly_parquet_sha256"]:
        raise ValueError("Holdout file changed")
    earliest=[]
    for item in metadata["raw_files"]:
        path=root/"data/raw/caiso"/item["path"]
        if sha256(path.read_bytes())!=item["sha256"]:raise ValueError("Holdout raw file changed")
        sidecar=json.loads(path.with_suffix(path.suffix+".json").read_text())
        if pd.Timestamp(sidecar["retrieved_at_utc"])<pd.Timestamp(lock["locked_at_utc"]):
            raise ValueError("Holdout retrieval predates the selection lock")
        earliest.append(sidecar["retrieved_at_utc"])
    heldout=pd.read_parquet(holdout_folder/"hourly.parquet")
    combined=pd.concat([daily_outcomes(historical),daily_outcomes(heldout)])
    frame=feature_candidates(combined)
    frame.to_csv(folder/"all_features_and_outcomes.csv",index_label="delivery_date")
    configs={name:{"family":"baseline"} for name in BASELINES}
    configs["ridge"]=lock["candidate_configurations"][lock["ridge_candidate"]]
    configs["random_forest"]=lock["candidate_configurations"][lock["forest_candidate"]]
    dates=pd.date_range(PROTOCOL["test_start"],PROTOCOL["test_end_exclusive"],inclusive="left")
    print("Scoring frozen choices on the new 2026 holdout; daily prequential refits...",flush=True)
    test=walk_forward(frame,dates,configs)
    test.to_csv(folder/"test_predictions.csv",index=False)
    validation=canonical_validation(folder,lock)
    validation["partition"]="validation";test["partition"]="test"
    predictions=pd.concat([validation,test],ignore_index=True)
    predictions.to_csv(folder/"predictions.csv",index=False)
    score_table(predictions,("partition","model")).to_csv(folder/"scores.csv",index=False)
    predictions["month"]=predictions.delivery_date.str[:7]
    folds=score_table(predictions,("partition","month","model"))
    folds.to_csv(folder/"monthly_scores.csv",index=False)
    # Regime labels are diagnostic outcomes, never model inputs.
    pretest=frame.loc[frame.index<=pd.Timestamp("2025-12-29")]
    threshold=float(pretest.actual_export_mwh.quantile(.75))
    slices=[]
    season={12:"DJF",1:"DJF",2:"DJF",3:"MAM",4:"MAM",5:"MAM",6:"JJA",7:"JJA",8:"JJA",9:"SON",10:"SON",11:"SON"}
    for partition,group in predictions.groupby("partition"):
        days=pd.to_datetime(group.delivery_date)
        negative=group.actual.lt(0)
        actual_days=frame.reindex(days)
        masks={"negative_daily_capture":negative.to_numpy(),"nonnegative_daily_capture":group.actual.ge(0).to_numpy(),
               "any_negative_hourly_price":actual_days.actual_has_negative_prices.fillna(False).to_numpy(dtype=bool),
               "high_solar_output":actual_days.actual_export_mwh.ge(threshold).to_numpy()}
        for label in ["DJF","MAM","JJA","SON"]:
            masks[f"season_{label}"]=np.array([season[d.month]==label for d in days])
        for label,mask in masks.items():
            selected=group.loc[mask]
            if len(selected):
                score=score_table(selected);score["partition"]=partition;score["regime"]=label;slices.append(score)
    pd.concat(slices,ignore_index=True).to_csv(folder/"error_slices.csv",index=False)
    # Interpretation snapshot: training and permutation outcomes are validation-only.
    train=frame.loc[(frame.index<=pd.Timestamp("2025-08-29")) & frame.actual.notna()]
    september=frame.loc[(frame.index>=pd.Timestamp("2025-09-01")) & (frame.index<=pd.Timestamp("2025-09-30")) & frame.actual.notna()]
    ridge=make_estimator(configs["ridge"]).fit(checked_matrix(train),train.actual)
    pd.DataFrame({"feature":FEATURES,"standardized_coefficient":ridge.named_steps["ridge"].coef_}).to_csv(folder/"ridge_coefficients.csv",index=False)
    forest=make_estimator(configs["random_forest"]).fit(checked_matrix(train),train.actual)
    importance=permutation_importance(forest,checked_matrix(september),september.actual,scoring="neg_mean_absolute_error",n_repeats=20,random_state=2025,n_jobs=1)
    pd.DataFrame({"feature":FEATURES,"mae_increase_mean":importance.importances_mean,"mae_increase_std":importance.importances_std}).to_csv(folder/"forest_importance.csv",index=False)
    comparison=paired_bootstrap(test,lock["selected_baseline"],lock["selected_ml"])
    scores=score_table(test).set_index("model")
    base_mae=float(scores.loc[lock["selected_baseline"],"mae"])
    ml_mae=float(scores.loc[lock["selected_ml"],"mae"])
    val_folds=folds.loc[folds.partition.eq("validation")].pivot(index="month",columns="model",values="mae")
    wins=int((val_folds[lock["selected_ml"]]<val_folds[lock["selected_baseline"]]).sum())
    improvement=(base_mae-ml_mae)/base_mae*100 if base_mae>0 else None
    established=bool(improvement is not None and improvement>=5 and comparison["ci95_low"]>0 and wins>=6)
    conclusion={"selected_baseline":lock["selected_baseline"],"selected_ml":lock["selected_ml"],
                "baseline_test_mae":base_mae,"ml_test_mae":ml_mae,"mae_improvement_pct":improvement,
                "validation_month_wins":wins,"validation_months":len(val_folds),
                "material_repeatable_improvement_established":established,**comparison,
                "high_output_threshold_mwh":threshold,"test_days":len(dates),"test_scored_days":int(frame.reindex(dates).actual.notna().sum()),
                "vintage_limitation":PROTOCOL["vintage_status"],"first_holdout_retrieval_utc":min(earliest)}
    (folder/"conclusion.json").write_text(json.dumps(conclusion,indent=2)+"\n")
    outputs=["test_predictions.csv","predictions.csv","scores.csv","monthly_scores.csv","error_slices.csv","ridge_coefficients.csv","forest_importance.csv","all_features_and_outcomes.csv","conclusion.json"]
    identity={"selection_lock_sha256":lock["lock_sha256"],"holdout_dataset_id":metadata["dataset_id"],
              "forecast_code_sha256":sha256(Path(__file__).read_bytes()),
              "software":{name:version(name) for name in ["scikit-learn","scipy","numpy","pandas"]},
              "outputs":{name:sha256((folder/name).read_bytes()) for name in outputs}}
    manifest={**identity,"experiment_id":sha256(json.dumps(identity,sort_keys=True).encode())[:16]}
    (folder/"experiment_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print("M3 experiment",manifest["experiment_id"],json.dumps(conclusion),flush=True)
    return manifest
