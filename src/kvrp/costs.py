"""Operating cost model in Indian rupees (supervisor comment 9).

Daily cost of a delivery plan = vehicles x (driver day + depreciation per day + insurance per day)
                               + kilometres x (fuel price / real fuel economy + maintenance per km)
A second labour variant pays drivers per hour of route duration instead of per vehicle day.
All unit values and their sources are listed in UNIT_COSTS and exported with the results.
"""
import pandas as pd

OPERATING_DAYS = 310            # delivery days per year (six days a week, minus holidays)
LIFE_YEARS = 5                  # economic life of a delivery vehicle
RESIDUAL = 0.20                 # resale value share after LIFE_YEARS
REAL_ECONOMY = 0.75             # urban fuel economy as share of the claimed (ARAI type) figure
OD_RATE = 0.02                  # own damage premium per year as share of ex-showroom price
WAGE_MONTH = 25000              # driver or rider cost per month (INR)
WORK_DAYS_MONTH = 26
SHIFT_HOURS = 9
CO2_KG_PER_L = {"petrol": 2.32, "diesel": 2.70}   # tank to wheel, US EPA (8.78 and 10.21 kg per US gallon)

FUEL_PRICE = {"petrol": 115.34, "diesel": 104.15}  # INR per litre, Kochi, 5 November 2026

VEHICLES = {
    20: dict(vehicle="Motorcycle with delivery box", model="Hero Splendor Plus", fuel="petrol",
             price=80013, economy_claimed=70.0, tp_premium=714, maint_km=0.50),
    40: dict(vehicle="Diesel cargo three wheeler", model="Piaggio Ape Xtra LDX", fuel="diesel",
             price=245000, economy_claimed=22.67, tp_premium=4492, maint_km=1.00),
    80: dict(vehicle="Small cargo van", model="Maruti Suzuki Eeco Cargo STD", fuel="petrol",
             price=538800, economy_claimed=20.2, tp_premium=16049, maint_km=1.50),
}

UNIT_COSTS = [
    ("Petrol price, Kochi", "115.34 INR/l", "fuelpricetoday.in/kochi, 5 Nov 2026"),
    ("Diesel price, Kochi", "104.15 INR/l", "bankbazaar.com and fuelpricetoday.in, 5 Nov 2026"),
    ("Motorcycle ex-showroom price, Kochi", "80,013 INR", "bikedekho.com Hero Splendor Plus, Nov 2026"),
    ("Motorcycle claimed economy", "70 km/l", "bikedekho.com (ARAI)"),
    ("Three wheeler ex-showroom price", "2.45 lakh INR", "91trucks.com Piaggio Ape Xtra LDX (2.45 to 2.55 lakh)"),
    ("Three wheeler claimed economy", "22.67 km/l", "trucks.tractorjunction.com Ape Xtra LDX"),
    ("Van ex-showroom price, Kochi", "5,38,800 INR", "cardekho.com Eeco Cargo STD, Nov 2026"),
    ("Van claimed economy", "20.2 km/l", "cardekho.com (ARAI)"),
    ("Third party premium, two wheeler 75 to 150 cc", "714 INR/yr", "MoRTH TP base premium rules 2022"),
    ("Third party premium, goods three wheeler", "4,492 INR/yr", "MoRTH TP base premium rules 2022"),
    ("Third party premium, goods vehicle up to 7,500 kg", "16,049 INR/yr", "MoRTH TP base premium rules 2022"),
    ("Own damage premium", "2 % of price per year", "assumption"),
    ("Driver or rider cost", "25,000 INR/month", "AmbitionBox Kochi delivery executive range 1.8 to 4.5 lakh/yr; "
     "Kerala minimum wage Ernakulam 14,366 INR/month (SGCMS, Aug 2025)"),
    ("Working days and shift", "26 days/month, 9 h", "assumption"),
    ("Real urban fuel economy", "75 % of claimed", "assumption"),
    ("Maintenance and tyres", "0.50 / 1.00 / 1.50 INR/km", "assumption (two wheeler / three wheeler / van)"),
    ("Depreciation", "5 years, 20 % residual", "assumption"),
    ("Operating days", "310 per year", "assumption"),
    ("CO2 factor", "2.32 kg/l petrol, 2.70 kg/l diesel", "US EPA Emission Factors for Greenhouse Gas Inventories"),
]


def unit_table():
    return pd.DataFrame(UNIT_COSTS, columns=["item", "value", "source"])


def vehicle_day_fixed(cap, p=None):
    p = p or {}
    v = VEHICLES[cap]
    price = v["price"] * p.get("price_mult", 1.0)
    dep = price * (1 - RESIDUAL) / (LIFE_YEARS * OPERATING_DAYS)
    ins = (v["tp_premium"] + p.get("od_rate", OD_RATE) * price) / OPERATING_DAYS
    return dep, ins


def per_km(cap, p=None):
    p = p or {}
    v = VEHICLES[cap]
    fuel_price = FUEL_PRICE[v["fuel"]] * p.get("fuel_mult", 1.0)
    economy = v["economy_claimed"] * p.get("real_economy", REAL_ECONOMY)
    return fuel_price / economy, v["maint_km"] * p.get("maint_mult", 1.0), 1.0 / economy


def plan_cost(veh, dist_km, dur_h, cap, p=None, labour="day"):
    """Daily cost components (INR) for one plan."""
    p = p or {}
    wage_day = p.get("wage_month", WAGE_MONTH) / WORK_DAYS_MONTH
    dep, ins = vehicle_day_fixed(cap, p)
    fuel_km, maint_km, l_per_km = per_km(cap, p)
    lab = veh * wage_day if labour == "day" else dur_h * wage_day / SHIFT_HOURS
    out = dict(labour=lab, depreciation=veh * dep, insurance=veh * ins, fuel=dist_km * fuel_km,
               maintenance=dist_km * maint_km)
    out["total"] = sum(out.values())
    out["fuel_l"] = dist_km * l_per_km
    out["co2_kg"] = out["fuel_l"] * CO2_KG_PER_L[VEHICLES[cap]["fuel"]]
    return out


def cost_frame(results, caps, p=None, labour="day"):
    """Add cost columns to a results table (one row per scenario, replication and approach)."""
    rows = []
    for _, r in results.iterrows():
        c = plan_cost(r["veh"], r["dist_km"], r["dur_h"], caps[r["sid"]], p, labour)
        rows.append(c)
    c = pd.DataFrame(rows, index=results.index).add_prefix("cost_")
    c = c.rename(columns={"cost_fuel_l": "fuel_l", "cost_co2_kg": "co2_kg"})
    return pd.concat([results, c], axis=1)
