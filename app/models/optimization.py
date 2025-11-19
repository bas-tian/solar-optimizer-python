from typing import Dict
from pyomo.environ import (
    ConcreteModel,
    Var,
    Objective,
    Constraint,
    NonNegativeReals,
    Binary,
    RangeSet,
    Param,
    SolverFactory,
    maximize,
    value,
)
from datetime import datetime, timedelta
# from app.entsoe.client import get_day_ahead_prices
from app.entsoe.client import get_day_ahead_series
from app.schemas.optimization import (
    OptimizationRequest,
    OptimizationResult,
    DayAheadOptimizationRequest,
    DayAheadOptimizationResult,
    IntradayOptimizationRequest,
    IntradayOptimizationResult,
)



def optimize_battery_operation(data: OptimizationRequest) -> Dict:
    prices = list(data.prices)
    pv = list(data.pv_profile)
    T = len(prices)

    if len(pv) != T:
        raise AssertionError("prices și pv_profile trebuie să aibă aceeași lungime")

    battery = data.battery
    dt = float(data.delta_t_hours)

    model = ConcreteModel()

    # Orizont de timp
    model.T = RangeSet(0, T - 1)

    # Parametri
    # Prețurile pot fi și negative, deci nu le forțăm NonNegativeReals.
    model.price = Param(
        model.T,
        initialize={t: float(prices[t]) for t in range(T)},
    )
    model.pv = Param(
        model.T,
        initialize={t: max(0.0, float(pv[t])) for t in range(T)},
        within=NonNegativeReals,
    )
    model.dt = Param(initialize=dt)

    model.capacity = Param(initialize=float(battery.capacity_kwh))
    model.p_charge_max = Param(initialize=float(battery.p_charge_max_kw))
    model.p_discharge_max = Param(initialize=float(battery.p_discharge_max_kw))
    model.soc_min = Param(initialize=float(battery.soc_min))
    model.soc_max = Param(initialize=float(battery.soc_max))
    model.soc_init = Param(initialize=float(battery.soc_init))
    model.eta_charge = Param(initialize=float(battery.eta_charge))
    model.eta_discharge = Param(initialize=float(battery.eta_discharge))

    # Variabile
    model.p_charge = Var(model.T, within=NonNegativeReals)        # [kW]
    model.p_discharge = Var(model.T, within=NonNegativeReals)     # [kW]
    model.p_pv_to_grid = Var(model.T, within=NonNegativeReals)    # [kW]
    model.p_curtail = Var(model.T, within=NonNegativeReals)       # [kW]
    model.soc = Var(model.T, within=NonNegativeReals)             # [kWh]

    model.u_charge = Var(model.T, within=Binary)
    model.u_discharge = Var(model.T, within=Binary)

    # 1 Balanță PV: PV = direct la grid + în baterie + curtail
    def pv_balance_rule(m, t):
        return m.pv[t] == m.p_pv_to_grid[t] + m.p_charge[t] + m.p_curtail[t]

    model.pv_balance = Constraint(model.T, rule=pv_balance_rule)

    # 2 Limite de putere pentru baterie
    def charge_limit_rule(m, t):
        return m.p_charge[t] <= m.p_charge_max * m.u_charge[t]

    model.charge_limit = Constraint(model.T, rule=charge_limit_rule)

    def discharge_limit_rule(m, t):
        return m.p_discharge[t] <= m.p_discharge_max * m.u_discharge[t]

    model.discharge_limit = Constraint(model.T, rule=discharge_limit_rule)

    # 3 Nu încărcăm și descărcăm simultan
    def no_simultaneous_rule(m, t):
        return m.u_charge[t] + m.u_discharge[t] <= 1

    model.no_simultaneous = Constraint(model.T, rule=no_simultaneous_rule)

    # 4 Dinamica SoC
    def soc_rule(m, t):
        if t == 0:
            return m.soc[t] == m.soc_init + (
                m.eta_charge * m.p_charge[t]
                - (1.0 / m.eta_discharge) * m.p_discharge[t]
            ) * m.dt
        else:
            return m.soc[t] == m.soc[t - 1] + (
                m.eta_charge * m.p_charge[t]
                - (1.0 / m.eta_discharge) * m.p_discharge[t]
            ) * m.dt

    model.soc_dyn = Constraint(model.T, rule=soc_rule)

    # 5 Bound-urile SoC
    def soc_min_rule(m, t):
        return m.soc[t] >= m.soc_min

    model.soc_min_c = Constraint(model.T, rule=soc_min_rule)

    def soc_max_rule(m, t):
        return m.soc[t] <= m.soc_max

    model.soc_max_c = Constraint(model.T, rule=soc_max_rule)

    def soc_capacity_rule(m, t):
        return m.soc[t] <= m.capacity

    model.soc_capacity_c = Constraint(model.T, rule=soc_capacity_rule)

    # 6 Obiectiv: max venitul din energie vândută la grid
    #    E = P [kW] * dt [h] -> [kWh]
    def obj_rule(m):
        return sum(
            m.price[t] * (m.p_pv_to_grid[t] + m.p_discharge[t]) * m.dt for t in m.T
        )

    model.obj = Objective(rule=obj_rule, sense=maximize)

    # ---- Rezolvare ----
    # Încearcă câțiva solvers standard (dacă ai instalați cbc / glpk / highs).
    solver = None
    for name in ("cbc", "glpk", "highs"):
        try:
            sf = SolverFactory(name)
            if sf is not None and sf.available():
                solver = sf
                break
        except Exception:
            continue

    if solver is None:
        # dacă nu ai niciun solver instalat, aici vei primi eroare la run-time
        raise RuntimeError(
            "No MILP solver available. Install glpk, cbc sau highs și asigură-te că e în PATH."
        )

    results = solver.solve(model, tee=False)

    # Extragem soluția
    p_charge_sol = [float(value(model.p_charge[t])) for t in model.T]
    p_discharge_sol = [float(value(model.p_discharge[t])) for t in model.T]
    p_export_sol = [
        float(value(model.p_pv_to_grid[t] + model.p_discharge[t])) for t in model.T
    ]
    soc_sol = [float(value(model.soc[t])) for t in model.T]
    objective_value = float(value(model.obj))

    return {
        "objective_value": objective_value,
        "p_charge": p_charge_sol,
        "p_discharge": p_discharge_sol,
        "p_export": p_export_sol,
        "soc": soc_sol,
    }

def run_dayahead_optimization(
    payload: DayAheadOptimizationRequest,
) -> DayAheadOptimizationResult:
    # 1) Get timestamps + prices from ENTSO-E (already enforced to 96 points)
    timestamps_raw, prices = get_day_ahead_series(
        bidding_zone=payload.bidding_zone,
        date_str=payload.date,
    )

    n_prices = len(prices)
    if n_prices == 0:
        raise ValueError("ENTSO-E returned 0 prices")

    if n_prices != 96:
        # Should not really happen anymore, get_day_ahead_series already enforces this.
        raise ValueError(
            f"ENTSO-E returned {n_prices} prices, expected 96 (15-min resolution)."
        )

    # 2) Compute resolution from timestamps (sanity check)
    if n_prices > 1:
        delta_t_entsoe = (timestamps_raw[1] - timestamps_raw[0]).total_seconds() / 3600.0
    else:
        delta_t_entsoe = 0.25  # fallback, shouldn't really happen

    expected_dt = 0.25  # 15 minutes

    # 3) Decide final delta_t_hours (must be 0.25)
    if payload.delta_t_hours is not None:
        delta_t_hours = float(payload.delta_t_hours)
        if abs(delta_t_hours - expected_dt) > 1e-6:
            raise ValueError(
                f"delta_t_hours from payload ({delta_t_hours}) is not 0.25 as expected "
                "pentru grid-ul de 96 × 15 minute."
            )
    else:
        delta_t_hours = expected_dt

    # Cross-check with ENTSO-E resolution
    if abs(delta_t_entsoe - expected_dt) > 1e-6:
        raise ValueError(
            f"ENTSO-E resolution is {delta_t_entsoe} h, but we expect 0.25 h "
            "pentru setup-ul de day-ahead."
        )

    # 4) Validate pv_profile length: must be 96 as well
    pv = list(payload.pv_profile)
    n_pv = len(pv)

    if n_pv != n_prices:
        raise ValueError(
            f"Lungimile nu se potrivesc: ENTSO-E a returnat {n_prices} prețuri, "
            f"dar pv_profile are {n_pv} valori."
        )

    # 5) Build internal optimization request
    opt_req = OptimizationRequest(
        prices=prices,
        pv_profile=pv,
        battery=payload.battery,
        delta_t_hours=delta_t_hours,
    )

    raw_result = optimize_battery_operation(opt_req)

    # 6) Use ENTSO-E timestamps directly in result
    timestamps = [ts.isoformat() for ts in timestamps_raw]

    return DayAheadOptimizationResult(
        bidding_zone=payload.bidding_zone,
        date=payload.date,
        delta_t_hours=delta_t_hours,
        timestamps=timestamps,
        prices=prices,
        pv_profile=pv,
        objective_value=raw_result["objective_value"],
        p_charge=raw_result["p_charge"],
        p_discharge=raw_result["p_discharge"],
        p_export=raw_result["p_export"],
        soc=raw_result["soc"],
    )

def run_intraday_optimization(
    payload: IntradayOptimizationRequest,
) -> IntradayOptimizationResult:
    """
    Intraday re-optimization:
      - primește direct timestamps + prețuri intraday + pv_profile
      - folosește SOC curent (soc_current) ca stare inițială
      - folosește același MILP core (optimize_battery_operation)
    """

    # 1) Parse timestamps
    try:
        ts_datetimes = [datetime.fromisoformat(ts) for ts in payload.timestamps]
    except Exception as e:
        raise ValueError(f"Nu pot parsa unul din timestamps: {e}")

    n = len(ts_datetimes)
    if n == 0:
        raise ValueError("Intraday: nu ai niciun timestamp în request")

    if len(payload.prices) != n:
        raise ValueError(
            f"Intraday: lungimile nu se potrivesc: {n} timestamps, "
            f"{len(payload.prices)} prices."
        )

    # 2) Align pv_profile la lungimea prețurilor
    pv = list(payload.pv_profile)
    n_pv = len(pv)

    if n_pv != n:
        diff = abs(n_pv - n)
        # poți ajusta pragul după gust
        if diff > 4:
            raise ValueError(
                f"Intraday: diferență prea mare între pv_profile ({n_pv}) și prices ({n})."
            )

        if n_pv > n:
            pv = pv[:n]
        else:
            last_val = pv[-1] if pv else 0.0
            pv = pv + [last_val] * (n - n_pv)

    # 3) delta_t_hours
    if payload.delta_t_hours is None:
        if n > 1:
            delta_t_hours = (ts_datetimes[1] - ts_datetimes[0]).total_seconds() / 3600.0
        else:
            delta_t_hours = 1.0
    else:
        delta_t_hours = float(payload.delta_t_hours)

    # 4) Construim un BatteryParams cu soc_init = soc_current
    battery = payload.battery.copy()
    battery.soc_init = payload.soc_current

    # 5) Construim request-ul intern pentru MILP
    opt_req = OptimizationRequest(
        prices=list(payload.prices),
        pv_profile=pv,
        battery=battery,
        delta_t_hours=delta_t_hours,
    )

    raw_result = optimize_battery_operation(opt_req)

    # 6) Pregătim răspunsul
    timestamps_iso = [ts.isoformat() for ts in ts_datetimes]

    return IntradayOptimizationResult(
        bidding_zone=payload.bidding_zone,
        now=payload.now,
        delta_t_hours=delta_t_hours,
        timestamps=timestamps_iso,
        prices=list(payload.prices),
        pv_profile=pv,
        objective_value=raw_result["objective_value"],
        p_charge=raw_result["p_charge"],
        p_discharge=raw_result["p_discharge"],
        p_export=raw_result["p_export"],
        soc=raw_result["soc"],
    )




