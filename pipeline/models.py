"""Rate and workload estimators.

Rate   = strikeouts per batter faced (K rate). Workload = batters faced (BF).
Every estimator is fit on training rows only (target seasons before the fold) and
returns predictions for the fold's rows. Nothing here reads a target-season outcome
of the rows being predicted.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LinearRegression, LogisticRegression, QuantileRegressor, Ridge
from sklearn.preprocessing import StandardScaler

from . import config as C
from .build_dataset import role_from

ROLES = ["starter", "reliever", "mixed", "opener"]
RATE_MIN, RATE_MAX = 0.0, 0.6


# ---------------------------------------------------------------- league environment


def league_rates(season_table: pd.DataFrame) -> dict[tuple[int, str], float]:
    """BF-weighted league K rate by season and role group (openers grouped with mixed for the prior)."""
    st = season_table[season_table["season"] >= C.FIRST_STAT_SEASON].copy()
    roles = [role_from(r.bf, r.gs, r.g, r.bf_sp, r.gs_sp)[0] for r in st.itertuples()]
    st["role_group"] = pd.Series(roles, index=st.index).replace({"opener": "mixed"})
    st = st[st["bf"] > 0]
    out = {}
    for (s, rg), g in st.groupby(["season", "role_group"]):
        out[(int(s), rg)] = g["so"].sum() / g["bf"].sum()
    for s, g in st.groupby("season"):
        out[(int(s), "all")] = g["so"].sum() / g["bf"].sum()
    return out


def add_features(df: pd.DataFrame, mu: dict, scale2020: bool) -> pd.DataFrame:
    X = df.copy()
    for k in (1, 2, 3):
        season_k = X["target_season"] - k
        f = np.where((season_k == C.SHORT_SEASON) & scale2020, C.FULL_SEASON_GAMES / C.SHORT_SEASON_GAMES, 1.0)
        for c in ("bf", "g", "gs"):
            X[f"w{c}_lag{k}"] = X[f"{c}_lag{k}"].fillna(0) * f
        X[f"so_lag{k}"] = X[f"so_lag{k}"].fillna(0)
        X[f"bf_lag{k}"] = X[f"bf_lag{k}"].fillna(0)
    X["role_group"] = X["role"].replace({"opener": "mixed"})
    X["mu"] = [mu.get((int(t) - 1, rg), mu.get((int(t) - 1, "all"))) for t, rg in zip(X["target_season"], X["role_group"])]
    X["age_c"] = X["age"].fillna(28.0) - 28.0
    X["starter_share"] = X["starter_share"].fillna(0.0)
    return X


# ---------------------------------------------------------------- rate models


@dataclass
class RateR1:
    """Shrunk, recency-weighted K rate: (sum w_k K_k + m*mu) / (sum w_k BF_k + m)."""
    w2: float = 0.8
    w3: float = 0.5
    m: float = 200.0
    age: bool = False
    age_slope: float = 0.0
    name: str = "R1"

    def raw(self, X: pd.DataFrame) -> pd.Series:
        w = (1.0, self.w2, self.w3)
        num = sum(w[k - 1] * X[f"so_lag{k}"] for k in (1, 2, 3)) + self.m * X["mu"]
        den = sum(w[k - 1] * X[f"bf_lag{k}"] for k in (1, 2, 3)) + self.m
        return num / den

    def fit(self, train: pd.DataFrame) -> "RateR1":
        if self.age:
            t = train[train["y_bf"] > 0]
            resid = t["y_k_rate"] - self.raw(t)
            A = np.column_stack([np.ones(len(t)), t["age_c"]])
            wts = np.sqrt(t["y_bf"].to_numpy())
            coef, *_ = np.linalg.lstsq(A * wts[:, None], resid.to_numpy() * wts, rcond=None)
            self.age_slope = float(coef[1])
        return self

    def predict(self, X: pd.DataFrame) -> pd.Series:
        r = self.raw(X) + (self.age_slope * X["age_c"] if self.age else 0.0)
        return r.clip(RATE_MIN, RATE_MAX)

    def params(self) -> dict:
        return {"w2": self.w2, "w3": self.w3, "m": self.m, "age": self.age, "age_slope_last_fit": round(self.age_slope, 6)}


def rate_matrix(X: pd.DataFrame) -> pd.DataFrame:
    F = pd.DataFrame(index=X.index)
    for k in (1, 2, 3):
        rk = np.where(X[f"bf_lag{k}"] > 0, X[f"so_lag{k}"] / X[f"bf_lag{k}"].where(X[f"bf_lag{k}"] > 0, 1), X["mu"])
        F[f"rate{k}"] = rk
        F[f"lbf{k}"] = np.log1p(X[f"bf_lag{k}"])
        F[f"rate{k}_x_lbf{k}"] = F[f"rate{k}"] * F[f"lbf{k}"]
    F["starter_share"] = X["starter_share"]
    F["age"] = X["age_c"]
    F["age2"] = X["age_c"] ** 2
    F["mu"] = X["mu"]
    for r in ROLES:
        F[f"role_{r}"] = (X["role"] == r).astype(float)
    return F


@dataclass
class RateR2:
    """Ridge regression on K rate, weighted by actual batters faced."""
    alpha: float = 10.0
    name: str = "R2"
    scaler: StandardScaler | None = None
    model: Ridge | None = None

    def fit(self, train: pd.DataFrame) -> "RateR2":
        t = train[train["y_bf"] > 0]
        F = rate_matrix(t)
        self.scaler = StandardScaler().fit(F)
        self.model = Ridge(alpha=self.alpha).fit(self.scaler.transform(F), t["y_k_rate"], sample_weight=t["y_bf"])
        return self

    def predict(self, X: pd.DataFrame) -> pd.Series:
        return pd.Series(self.model.predict(self.scaler.transform(rate_matrix(X))), index=X.index).clip(RATE_MIN, RATE_MAX)

    def params(self) -> dict:
        return {"alpha": self.alpha}

    def coefficients(self, X: pd.DataFrame) -> dict:
        """Coefficients on standardized features (comparable sizes)."""
        return dict(zip(rate_matrix(X.head(1)).columns, np.round(self.model.coef_, 5)))


# ---------------------------------------------------------------- workload models


def workload_matrix(X: pd.DataFrame) -> pd.DataFrame:
    F = pd.DataFrame(index=X.index)
    for k in (1, 2, 3):
        F[f"bf{k}"] = X[f"wbf_lag{k}"]
        F[f"g{k}"] = X[f"wg_lag{k}"]
        F[f"gs{k}"] = X[f"wgs_lag{k}"]
    F["starter_share"] = X["starter_share"]
    F["share_x_bf1"] = X["starter_share"] * X["wbf_lag1"]
    F["since_active"] = X["seasons_since_active"].astype(float)
    F["zero_seasons"] = X["zero_seasons_last3"].astype(float)
    F["age"] = X["age_c"]
    F["age2"] = X["age_c"] ** 2
    F["log_career_bf"] = np.log1p(X["career_bf_before"])
    for r in ROLES:
        F[f"role_{r}"] = (X["role"] == r).astype(float)
    return F


@dataclass
class WorkW1:
    """Role-specific linear rule: BF ~ BF lags (OLS per role group; pooled when a group is small)."""
    name: str = "W1"
    models: dict = field(default_factory=dict)

    def fit(self, train: pd.DataFrame) -> "WorkW1":
        cols = ["wbf_lag1", "wbf_lag2", "wbf_lag3"]
        self.models = {"_all": LinearRegression().fit(train[cols], train["y_bf"])}
        for rg, g in train.groupby("role_group"):
            if len(g) >= 50:
                self.models[rg] = LinearRegression().fit(g[cols], g["y_bf"])
        return self

    def predict(self, X: pd.DataFrame) -> pd.Series:
        cols = ["wbf_lag1", "wbf_lag2", "wbf_lag3"]
        out = pd.Series(0.0, index=X.index)
        for rg, g in X.groupby("role_group"):
            m = self.models.get(rg, self.models["_all"])
            out.loc[g.index] = m.predict(g[cols])
        return out.clip(lower=0)

    def params(self) -> dict:
        return {}


@dataclass
class WorkW2:
    """Ridge regression on batters faced."""
    alpha: float = 10.0
    name: str = "W2"
    scaler: StandardScaler | None = None
    model: Ridge | None = None

    def fit(self, train: pd.DataFrame) -> "WorkW2":
        F = workload_matrix(train)
        self.scaler = StandardScaler().fit(F)
        self.model = Ridge(alpha=self.alpha).fit(self.scaler.transform(F), train["y_bf"])
        return self

    def predict(self, X: pd.DataFrame) -> pd.Series:
        return pd.Series(self.model.predict(self.scaler.transform(workload_matrix(X))), index=X.index).clip(lower=0)

    def params(self) -> dict:
        return {"alpha": self.alpha}


@dataclass
class WorkW3:
    """Two stages: probability of pitching (logistic) x expected BF if active (ridge)."""
    C_: float = 1.0
    alpha: float = 10.0
    name: str = "W3"
    scaler: StandardScaler | None = None
    clf: LogisticRegression | None = None
    reg: Ridge | None = None

    def fit(self, train: pd.DataFrame) -> "WorkW3":
        F = workload_matrix(train)
        self.scaler = StandardScaler().fit(F)
        Z = self.scaler.transform(F)
        active = (train["y_bf"] > 0).to_numpy()
        self.clf = LogisticRegression(C=self.C_, max_iter=5000).fit(Z, active)
        self.reg = Ridge(alpha=self.alpha).fit(Z[active], train["y_bf"].to_numpy()[active])
        return self

    def p_active(self, X: pd.DataFrame) -> pd.Series:
        return pd.Series(self.clf.predict_proba(self.scaler.transform(workload_matrix(X)))[:, 1], index=X.index)

    def predict(self, X: pd.DataFrame) -> pd.Series:
        Z = self.scaler.transform(workload_matrix(X))
        p = self.clf.predict_proba(Z)[:, 1]
        e = np.clip(self.reg.predict(Z), 0, None)
        return pd.Series(p * e, index=X.index)

    def params(self) -> dict:
        return {"C": self.C_, "alpha": self.alpha}


@dataclass
class WorkW4:
    """Median (absolute-loss) linear regression with an L1 penalty."""
    alpha: float = 0.0
    name: str = "W4"
    scaler: StandardScaler | None = None
    model: QuantileRegressor | None = None

    def fit(self, train: pd.DataFrame) -> "WorkW4":
        F = workload_matrix(train)
        self.scaler = StandardScaler().fit(F)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            self.model = QuantileRegressor(quantile=0.5, alpha=self.alpha, solver="highs").fit(self.scaler.transform(F), train["y_bf"])
        return self

    def predict(self, X: pd.DataFrame) -> pd.Series:
        return pd.Series(self.model.predict(self.scaler.transform(workload_matrix(X))), index=X.index).clip(lower=0)

    def params(self) -> dict:
        return {"alpha": self.alpha}


COMPLEXITY = {"R1": 1, "R2": 2, "W1": 1, "W2": 2, "W4": 3, "W3": 4}


def make_rate(spec: dict):
    return RateR1(**{k: v for k, v in spec.items() if k in ("w2", "w3", "m", "age")}) if spec["model"] == "R1" else RateR2(alpha=spec["alpha"])


def make_work(spec: dict):
    m = spec["model"]
    if m == "W1":
        return WorkW1()
    if m == "W2":
        return WorkW2(alpha=spec["alpha"])
    if m == "W3":
        return WorkW3(C_=spec["C"], alpha=spec["alpha"])
    return WorkW4(alpha=spec["alpha"])
