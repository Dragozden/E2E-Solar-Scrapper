import argparse
import math
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
import sys
from jinja2 import Environment, StrictUndefined

parser = argparse.ArgumentParser(description="Simulate one complete PVGIS year using project DC/AC macros.")
parser.add_argument("--weather", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--array-kw", type=float, required=True)
parser.add_argument("--inverter-kw", type=float, required=True)
parser.add_argument("--gamma-pct-c", type=float, required=True)
parser.add_argument("--efficiency", type=float, default=0.96)
parser.add_argument("--optical-loss", type=float, default=0.02)
parser.add_argument("--dc-loss", type=float, default=0.06)
parser.add_argument("--module-efficiency", type=float, default=0.20, help="Module efficiency fraction for thermal model")
parser.add_argument("--thermal-u", type=float, default=29, help="Constant heat-loss coefficient W/m2/K; wind term is zero")
parser.add_argument("--absorption", type=float, default=0.9)
args = parser.parse_args()
values = (args.array_kw, args.inverter_kw, args.gamma_pct_c, args.efficiency, args.optical_loss, args.dc_loss, args.module_efficiency, args.thermal_u, args.absorption)
if not all(math.isfinite(x) for x in values):
    parser.error("Parameters must be finite")
if args.array_kw <= 0 or args.inverter_kw <= 0 or args.gamma_pct_c >= 0:
    parser.error("Positive power and negative power temperature coefficient required")
if not 0 < args.efficiency <= 1 or not 0 <= args.optical_loss < 1 or not 0 <= args.dc_loss < 1:
    parser.error("Invalid efficiency or loss fraction")
if not 0 < args.module_efficiency < 1 or args.thermal_u <= 0 or not 0 < args.absorption <= 1:
    parser.error("Invalid thermal model parameters")
if args.output.exists():
    parser.error("Output already exists; choose a new path")
repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo))
from scraper.load import get_connection

source = args.weather
raw = source.read_bytes()
weather = json.loads(raw)
rows = weather["outputs"]["hourly"]
year = int(rows[0]["time"][:4])
start = datetime(year, 1, 1)
hours_in_year = int((datetime(year+1, 1, 1)-start).total_seconds()/3600)
if len(rows) != hours_in_year or any(datetime.strptime(row["time"], "%Y%m%d:%H%M") != datetime.strptime(rows[0]["time"], "%Y%m%d:%H%M") + timedelta(hours=i) for i,row in enumerate(rows)):
    raise ValueError("Expected complete consecutive hourly year")
if datetime.strptime(rows[0]["time"], "%Y%m%d:%H%M").replace(minute=0) != start:
    raise ValueError("Series must begin on January 1")
for row in rows:
    if not all(math.isfinite(row[k]) for k in ("G(i)", "T2m")) or row["G(i)"] < 0:
        raise ValueError("Invalid weather value")
parameters = dict(array_w=args.array_kw*1000, inverter_w=args.inverter_kw*1000,
                  gamma=args.gamma_pct_c, eta=args.efficiency, absorption=args.absorption,
                  module_efficiency=args.module_efficiency, thermal_u=args.thermal_u,
                  optical_loss=args.optical_loss, dc_loss=args.dc_loss)
macros = repo / "dbt/solar_dbt/macros"
code = "\n".join((macros / name).read_text() for name in ("pv_interval_dc.sql", "pv_interval_ac.sql"))
query = """
with weather as (
    select left(r->>'time', 6) as month, (r->>'G(i)')::numeric as poa,
           (r->>'T2m')::numeric as ambient from jsonb_array_elements(%(weather)s::jsonb) r
), inputs as (
    select month, poa, poa * (1-%(optical_loss)s) as effective_irradiance_w_m2,
           ambient + poa * %(absorption)s * (1-%(module_efficiency)s) / %(thermal_u)s as cell_c,
           %(array_w)s as array_power_stc_w, %(gamma)s as temp_coeff_pmax_pct_c, 1 as interval_hours
    from weather
), gross as ({{ pv_interval_dc('inputs') }}), net as (
    select month, interval_hours, poa, dc_power_w as gross_dc_w,
           dc_power_w*(1-%(dc_loss)s) as dc_power_w,
           %(inverter_w)s as rated_ac_w, %(eta)s as nominal_efficiency from gross
), ac as ({{ pv_interval_ac('net') }})
select month,count(*),count(ac_energy_kwh),sum(gross_dc_w)/1000,sum(dc_power_w)/1000,sum(ac_energy_kwh)
from ac group by month order by month
"""
with get_connection() as conn:
    conn.execute("SET TRANSACTION READ ONLY")
    results = conn.execute(Environment(undefined=StrictUndefined).from_string(code + query).render(),
                           {**parameters, "weather":json.dumps(rows)}).fetchall()
monthly = []
for month, hours, valid, gross, net, ac in results:
    assert hours == valid and 0 <= ac <= net <= gross
    monthly.append(dict(month=month, hours=hours, gross_dc_kwh=float(gross), net_dc_kwh=float(net), ac_kwh=float(ac)))
assert len(monthly)==12 and sum(r["hours"] for r in monthly)==hours_in_year
model_hashes = {name: hashlib.sha256((macros/name).read_bytes()).hexdigest()
                for name in ("pv_interval_dc.sql", "pv_interval_ac.sql")}
report = dict(model_sha256=model_hashes,
              simulator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              weather_metadata=weather["inputs"], weather_sha256=hashlib.sha256(raw).hexdigest(),
              assumptions=parameters, thermal_model="PVsyst freestanding; Uv=0",
              interval_assumption="Each hourly sample represents one hour; POA adjusted by constant optical loss.",
              monthly=monthly, annual={k:round(sum(r[k] for r in monthly),3) for k in ("gross_dc_kwh","net_dc_kwh","ac_kwh")})
target=args.output
with target.open("x", encoding="utf-8") as output:
    json.dump(report, output, indent=2)
assert json.loads(target.read_text())==report
print(report["annual"])
