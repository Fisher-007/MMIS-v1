import argparse
import csv
from contextlib import contextmanager, redirect_stdout
import filecmp
import gzip
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
from time import perf_counter
import xml.etree.ElementTree as ET

import numpy as np

from micro.runlog import LOG, ROOT, new_run, progress, run_logged, start_log


TYPE = ROOT / "data/sumo/T.es3.rou.xml"
INTERVAL = 900
PERIODS_PER_HOUR = 4
METHOD_NAMES = {"DUA": "SUMO+DUA", "LIF": "MMIS-LIF", "CIF": "MMIS-CIF"}


def scale_name(value):
    rounded = f"{value:.2f}"
    return rounded if float(rounded) == value else str(value)


def network_path(network):
    return ROOT / "data/sumo" / network / f"{network}.net.xml"


def write_json(path, values):
    path.write_text(json.dumps(values, indent=2) + "\n")


def distribute_departures(path, periods, release, wave_seconds):
    if release == "start":
        return
    tree = ET.parse(path)
    root = tree.getroot()
    groups = [[] for _ in range(periods)]
    for trip in root.findall("trip"):
        groups[int(trip.get("depart")) // INTERVAL].append(trip)
    root[:] = [element for element in root if element.tag != "trip"]
    width = INTERVAL if release == "uniform" else wave_seconds
    for p, trips in enumerate(groups):
        random.Random(71 + p % PERIODS_PER_HOUR).shuffle(trips)
        for i, trip in enumerate(trips):
            departure = (p+1)*INTERVAL - width + i*width//len(trips)
            trip.set("depart", str(departure))
            root.append(trip)
    tree.write(path, encoding="utf-8", xml_declaration=True)


def prepare(work, network, periods, scale, period_dir, release, wave_seconds, solver_flags, demand):
    from macro.OD.select_od import generate_input
    from micro.utils.a2i import micro_trip_generate

    source = work / "input"
    source.mkdir(parents=True, exist_ok=True)
    count = generate_input(demand, periods, 0, scale, str(source), network, "link-based", period_dir=period_dir)
    if not count:
        raise ValueError(f"No trips at demand scale {scale:g}. Check the OD counts and --scale.")
    micro_trip_generate(TYPE, str(source / f"{network}_od"), source / "trips.xml", periods, "link-based")
    distribute_departures(source / "trips.xml", periods, release, wave_seconds)
    progress.info("Prepared %d trips in %d periods for all methods", count, periods)
    solver = work / "solver"
    run_logged(["g++", "-std=c++11", "-O2", ROOT / "macro/iGP/iGP-MMI.cpp", "-o", solver], work / "build.log")
    with (work / "parameters.csv").open("w") as f:
        subprocess.run([str(solver), "--es3-parameters", network, *solver_flags], stdout=f, check=True)


@contextmanager
def simulation(work, routes, periods, network, weights=False, samples=False):
    import traci
    import traci.constants as tc

    net_file = network_path(network)
    additional = ET.Element("additional")
    if weights:
        ET.SubElement(additional, "edgeData", id="weights", period="900", file=str(work / "weights.xml"),
                      excludeEmpty="true", minSamples="1", writeAttributes="traveltime sampledSeconds")
    if samples:
        ET.SubElement(additional, "edgeData", id="samples", period="15", file=str(work / "samples.xml"),
                      excludeEmpty="true", minSamples="0", writeAttributes="sampledSeconds")
    ET.ElementTree(additional).write(work / "measure.add.xml")
    cmd = ["sumo", "-n", str(net_file), "-r", str(routes), "-a", str(work / "measure.add.xml"),
           "--seed", "7", "--no-step-log", "--time-to-teleport", "0", "--end", str(periods * INTERVAL),
           "--tripinfo-output", str(work / "trips.xml"), "--summary-output", str(work / "summary.xml"),
           "--error-log", str(work / "sumo.log")]
    with (work / "traci.log").open("w") as startup, redirect_stdout(startup):
        traci.start(cmd, stdout=startup)
    try:
        conn = traci.getConnection()
        variables = {"departed": tc.VAR_DEPARTED_VEHICLES_NUMBER, "arrived": tc.VAR_ARRIVED_VEHICLES_NUMBER,
                     "teleports": tc.VAR_TELEPORT_STARTING_VEHICLES_NUMBER, "collisions": tc.VAR_COLLIDING_VEHICLES_NUMBER}
        conn.simulation.subscribe(tuple(variables.values()))
        yield conn, variables, dict.fromkeys(variables, 0)
    finally:
        traci.close()


def advance_period(conn, variables, totals):
    for _ in range(INTERVAL):
        conn.simulationStep()
        events = conn.simulation.getSubscriptionResults()
        for name, variable in variables.items():
            totals[name] += events[variable]
    return totals.copy()


def simulate_routes(folder, routes, n_periods, network, samples=False):
    with simulation(folder, routes, n_periods, network, weights=True, samples=samples) as session:
        return [advance_period(*session) for _ in range(n_periods)]


def completed_times(path):
    return [float(e.get("duration")) for e in ET.parse(path).iter("tripinfo")]


def run_dua(work, iterations, n_periods, network):
    net_file = network_path(network)
    folder = work / "DUA"
    folder.mkdir(exist_ok=True)
    demand = work / "input/trips.xml"
    history, durations = [], []
    started = perf_counter()
    for i in range(1, iterations+1):
        iteration = folder / f"iter-{i:02}"
        iteration.mkdir(exist_ok=True)
        routes = iteration / "selected.rou.xml"
        args = ["duarouter", "-n", str(net_file), "-r", str(demand), "-o", str(routes),
                "--alternatives-output", str(iteration / "alternatives.xml"), "--route-choice-method", "gawron",
                "--gawron.a", ".5", "--gawron.beta", ".9", "--max-alternatives", "5", "--weights.expand",
                "--routing-algorithm", "dijkstra", "--seed", "7", "--begin", "0",
                "--end", str(n_periods*INTERVAL), "--no-step-log"]
        if history:
            args += ["--weight-files", str(previous / "weights.xml")]
        progress.info("SUMO+DUA iteration %d/%d", i, iterations)
        subprocess.run(args + ["--log", str(iteration / "duarouter.log")], check=True, stdout=subprocess.DEVNULL)
        stats = simulate_routes(iteration, routes, n_periods, network)
        trips = completed_times(iteration / "trips.xml")
        durations.append(statistics.mean(trips) if trips else None)
        window = durations[-3:]
        rel_sd = statistics.pstdev(window) / statistics.mean(window) if len(window) == 3 and all(window) else None
        history.append(dict(iteration=i, mean_duration=durations[-1], relative_sd=rel_sd, **stats[-1]))
        write_json(folder / "iterations.json", history)
        progress.info("  %d arrivals", stats[-1]["arrived"])
        previous, demand = iteration, iteration / "alternatives.xml"
        if rel_sd is not None and rel_sd < 1e-6:
            break
    assignment_wall = perf_counter() - started
    shutil.copyfile(routes, folder / "selected.rou.xml")
    progress.info("SUMO+DUA replaying final routes for 15-second link measurements")
    stats = simulate_routes(folder, folder / "selected.rou.xml", n_periods, network, samples=True)
    if stats[-1] != {key: history[-1][key] for key in stats[-1]}:
        raise RuntimeError("The selected DUA routes gave different counts when replayed.")
    write_json(folder / "run.json", dict(periods=stats, assignment_seconds=assignment_wall,
               total_seconds=perf_counter()-started, iterations=len(history), converged=bool(rel_sd is not None and rel_sd < 1e-6)))


def run_mmis(work, model, n_periods, network, solver_flags):
    from micro.utils.a2i import mmis_vehrou_generate
    from micro.utils.i2a import collect_vehicles_number

    folder = work / model
    folder.mkdir(exist_ok=True)
    shutil.copyfile(work / f"input/{network}_od_1.csv", folder / f"{network}_od_1.csv")
    reference = read_trips(work / "input/trips.xml")
    manifest_order = {vid: i for i, vid in enumerate(reference)}
    spread = any(depart % INTERVAL for _, _, depart in reference.values())
    added = set()
    route_ids = {}
    periods, assignment_wall = [], 0
    started = perf_counter()
    with simulation(folder, TYPE, n_periods, network, samples=True) as (conn, variables, totals):
        for period in range(1, n_periods+1):
            progress.info("MMIS-%s period %d/%d", model, period, n_periods)
            before = perf_counter()
            if period > 1:
                collect_vehicles_number(conn, network, period-1, work, folder, "link-based")
            solver_log = folder / f"solver_{period}.log"
            run_logged([work / "solver", str(period), folder, network, "link-based", model, *solver_flags], solver_log)
            gap = float(solver_log.read_text().split("UEGap: ")[-1])
            routes = folder / f"routes_{period}.xml"
            mmis_vehrou_generate(TYPE, folder / f"{network}_od_{period}.csv", folder / f"paths_{period}.txt",
                                 routes, period, 0)
            carried = 0
            route_tree = ET.parse(routes)
            vehicles = list(route_tree.iter("vehicle"))
            if spread:
                vehicles.sort(key=lambda v: manifest_order[v.get("id")])
            for vehicle in vehicles:
                vid = vehicle.get("id")
                edges = vehicle.find("route").get("edges").split()
                origin, destination, scheduled = reference[vid]
                vehicle.set("depart", str(scheduled))
                if vid in added:
                    conn.vehicle.setRoute(vid, edges)
                    carried += 1
                else:
                    if (origin, destination) != (edges[0], edges[-1]) or scheduled // INTERVAL != period-1:
                        raise RuntimeError(f"Trip {vid} differs between MMIS and DUA")
                    key = tuple(edges)
                    if key not in route_ids:
                        route_ids[key] = f"r{len(route_ids)}"
                        conn.route.add(route_ids[key], edges)
                    conn.vehicle.add(vid, route_ids[key], typeID="type1", depart=str(scheduled))
                    added.add(vid)
            if spread:
                root = route_tree.getroot()
                root[:] = [root.find("vType")] + vehicles
                route_tree.write(routes, encoding="utf-8", xml_declaration=True)
            assignment_wall += perf_counter() - before
            periods.append(dict(advance_period(conn, variables, totals), carried=carried, gap=gap))
            conn.simulation.saveState(str(folder / f"state_{period}.xml"))
            progress.info("  %d cumulative arrivals, %d carried into this period", periods[-1]["arrived"], carried)
    if added != set(reference):
        raise RuntimeError("MMIS did not introduce the full common demand")
    write_json(folder / "run.json", dict(periods=periods, assignment_seconds=assignment_wall,
               total_seconds=perf_counter()-started))


def read_plans(folder, method, index, demand, n_periods, routes=None):
    volumes = np.zeros((n_periods, len(index)))
    if method == "DUA":
        seen = set()
        for veh in ET.parse(routes or folder / "selected.rou.xml").iter("vehicle"):
            vid = veh.get("id")
            route = veh.find("route").get("edges").split()
            depart = int(float(veh.get("depart")))
            origin, destination, scheduled = demand[vid]
            if vid in seen or scheduled != depart or (origin is not None and (origin, destination) != (route[0], route[-1])):
                raise ValueError(f"Selected DUA route differs from demand for {vid}")
            seen.add(vid)
            for edge in route:
                if edge in index:
                    volumes[depart // INTERVAL, index[edge]] += 1
        if seen != set(demand):
            raise ValueError("Incomplete DUA route set")
    else:
        for period in range(n_periods):
            with (folder / f"UE_result_{period+1}.csv").open() as f:
                table = {edge: float(count) for edge, count, _ in csv.reader(f)}
            if table.keys() != index.keys():
                raise ValueError("Assignment and network have different link sets")
            volumes[period] = [table[e] for e in index]
    return volumes


def read_occupancies(files, index, n_periods):
    vehicles = np.zeros((n_periods, len(index)))
    for path, start, stop in files:
        for _, element in ET.iterparse(path, events=["end"]):
            if element.tag != "interval":
                continue
            if (float(element.get("begin")), float(element.get("end"))) != (start, start + 15):
                raise ValueError(f"Missing 15-second sample at {start} in {path}")
            for edge in element:
                link = edge.get("id")
                if link in index:
                    vehicles[start // INTERVAL, index[link]] += float(edge.get("sampledSeconds"))
            start += 15
            element.clear()
        if start != stop:
            raise ValueError(f"Incomplete SUMO measurements in {path}")
    return vehicles / INTERVAL


def normalized(values):
    low = values.min(axis=1, keepdims=True)
    span = values.max(axis=1, keepdims=True) - low
    return np.divide(values-low, span, out=np.zeros_like(values), where=span != 0)


def save_rows(path, rows):
    with path.open("w", newline="") as f:
        fields = list(dict.fromkeys(key for row in rows for key in row))
        output = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        output.writeheader()
        output.writerows(rows)


def read_trips(path):
    return {trip.get("id"): (trip.get("from"), trip.get("to"), int(float(trip.get("depart"))))
            for trip in ET.parse(path).iter("trip")}


def score_links(writer, scale, method, index, planned, samples):
    observed = read_occupancies(samples, index, len(planned))
    delta = normalized(observed) - normalized(planned)
    for p in range(len(planned)):
        for link, i in index.items():
            writer.writerow((scale, method, p + 1, link, f"{planned[p,i]:.10g}",
                             f"{observed[p,i]:.10g}", f"{delta[p,i]:.10g}"))
    return np.sqrt((delta**2).mean()), np.sqrt((delta**2).mean(axis=1))


def comparison_rows(writer, runs, scales, methods, index):
    summary, periods, iterations = [], [], []
    for scale in scales:
        scenario = runs if (runs / "input/trips.xml").is_file() else runs / scale_name(scale)
        demand = read_trips(scenario / "input/trips.xml")
        for method in methods:
            folder = scenario / method
            run = json.loads((folder / "run.json").read_text())
            n_periods = len(run["periods"])
            progress.info("Calculating AFE for %s at demand scale %g", METHOD_NAMES[method], scale)
            planned = read_plans(folder, method, index, demand, n_periods)
            samples = [(folder / "samples.xml", 0, n_periods * INTERVAL)]
            afe, period_afe = score_links(writer, scale, method, index, planned, samples)
            for p, counts in enumerate(run["periods"]):
                new = sum(depart // INTERVAL == p for _, _, depart in demand.values())
                carried = counts.get("carried")
                if carried is not None:
                    expected = sum(depart < p*INTERVAL for _, _, depart in demand.values())
                    if p:
                        expected -= run["periods"][p-1]["arrived"]
                    if carried != expected:
                        raise ValueError(f"Lost carried vehicles in {folder} period {p+1}")
                periods.append(dict(scale=scale, method=method, period=p+1, new_vehicles=new,
                                    afe=period_afe[p], carried=carried, ue_gap=counts.get("gap"),
                                    departed_cumulative=counts["departed"], arrived_cumulative=counts["arrived"]))
            trips = ET.parse(folder / "trips.xml").getroot().findall("tripinfo")
            last = run["periods"][-1]
            if len(trips) != last["arrived"]:
                raise ValueError(f"Inconsistent completed trip records in {folder}")
            summary.append(dict(scale=scale, method=method, vehicles=len(demand), afe=afe,
                                departed=last["departed"], arrived=len(trips), unfinished=len(demand)-len(trips),
                                mean_trip_s=np.mean([float(t.get("duration")) for t in trips]) if trips else None,
                                mean_depart_delay_s=np.mean([float(t.get("departDelay")) for t in trips]) if trips else None,
                                assignment_s=run["assignment_seconds"], total_s=run["total_seconds"],
                                teleports=last["teleports"], collision_involvements=last["collisions"],
                                iterations=run.get("iterations"), converged=run.get("converged")))
            if "commands" in last:
                summary[-1].update(speed_commands=last["commands"], following_commands=last["following"])
            if method == "DUA":
                for row in json.loads((folder / "iterations.json").read_text()):
                    iterations.append(dict(scale=scale, **row))
    return summary, periods, iterations


def standalone_folders(record):
    folders = {"DUA": record / "micro", "LIF": record / "MMIS/LIF", "CIF": record / "MMIS/CIF"}
    if not folders["CIF"].is_dir():
        folders["CIF"] = record / "MMIS/MMI"
    return {name: folder for name, folder in folders.items() if folder.is_dir()}


def saved_settings(runs, network):
    folders = standalone_folders(runs)
    if folders:
        saved = {"methods": list(folders)}
        for folder in folders.values():
            path = folder / "settings.json"
            if path.is_file():
                metadata = json.loads(path.read_text())
                if metadata["network"] != network:
                    raise ValueError(f"The saved simulation uses network {metadata['network']}")
                saved["scales"] = [metadata["scale"]]
                break
        if "scales" not in saved:
            match = re.search(r"-([\d.]+)x(?:-\d+)?$", runs.name)
            if match:
                saved["scales"] = [float(match[1])]
        return saved
    path = runs.parent / "settings.json"
    if path.is_file():
        saved = json.loads(path.read_text())
        if saved["network"] != network:
            raise ValueError(f"The saved comparison uses network {saved['network']}")
        return saved
    if (runs / "input/trips.xml").is_file():
        try:
            return {"scales": [float(runs.name)]}
        except ValueError:
            pass
    return {}


def standalone_samples(folder, method, index, n_periods):
    directory = folder / "samples/freq15"
    if not directory.is_dir():
        raise ValueError(f"AFE needs the 15-second samples. Run {method} with --sample --freq 15.")
    for edge in index:
        if method == "DUA":
            yield directory / f"link_{edge}.xml", 0, n_periods * INTERVAL
        else:
            for p in range(n_periods):
                yield directory / f"link_{edge}_{p + 1}.xml", p * INTERVAL, (p + 1) * INTERVAL


def standalone_rows(writer, record, network, scale, methods, index, folders):
    summary, periods = [], []
    inputs = folders[methods[0]] / "input"
    if not inputs.is_dir():
        inputs = record / "input"
    n_periods = len(list(inputs.glob(f"{network}_od_*.csv")))
    if not n_periods:
        raise ValueError(f"No period OD files for {network} under {inputs}")
    new_vehicles = []
    for p in range(1, n_periods + 1):
        with (inputs / f"{network}_od_{p}.csv").open() as f:
            new_vehicles.append(sum(int(row[2]) for row in csv.reader(f)))
    for method in methods:
        folder = folders[method]
        progress.info("Calculating AFE from %s", folder)
        if (folder / "input").is_dir() and (folder / "input") != inputs:
            for p in range(1, n_periods + 1):
                name = f"{network}_od_{p}.csv"
                if not filecmp.cmp(inputs / name, folder / "input" / name, shallow=False):
                    raise ValueError(f"The standalone methods used different OD inputs in period {p}.")
        demand = read_trips(folder / f"{network}.trip.xml") if method == "DUA" else {}
        planned = read_plans(folder, method, index, demand, n_periods, routes=folder / f"{network}.rou.xml")
        samples = standalone_samples(folder, method, index, n_periods)
        afe, period_afe = score_links(writer, scale, method, index, planned, samples)
        summary.append(dict(scale=scale, method=method, vehicles=sum(new_vehicles), afe=afe))
        for p, value in enumerate(period_afe):
            periods.append(dict(scale=scale, method=method, period=p + 1, new_vehicles=new_vehicles[p], afe=value))
    return summary, periods, []


def evaluate(runs, results, scales, network, methods):
    results.mkdir(parents=True, exist_ok=True)
    link_file = runs / f"{network}_link.csv"
    if not link_file.is_file():
        link_file = ROOT / f"data/macro/{network}/{network}_link.csv"
    with link_file.open() as f:
        index = {row[0]: i for i, row in enumerate(csv.reader(f))}
    with gzip.open(results / "link_periods.csv.gz", "wt", newline="") as raw:
        writer = csv.writer(raw, lineterminator="\n")
        writer.writerow(("scale", "method", "period", "link", "planned_vehicles", "mean_vehicles", "normalized_error"))
        folders = standalone_folders(runs)
        if folders:
            summary, periods, iterations = standalone_rows(writer, runs, network, scales[0], methods, index, folders)
        else:
            summary, periods, iterations = comparison_rows(writer, runs, scales, methods, index)
    save_rows(results / "summary.csv", summary)
    save_rows(results / "periods.csv", periods)
    if iterations:
        save_rows(results / "dua_iterations.csv", iterations)
    return summary


def print_comparison(summary, scales, methods):
    by_method = {(row["scale"], row["method"]): row["afe"] for row in summary}
    progress.info("Whole-run AFE (lower is better)")
    progress.info("%10s %s", "Scale", " ".join(f"{METHOD_NAMES[m]:>13}" for m in methods))
    for scale in scales:
        scores = " ".join(f"{by_method[scale, m]:13.6f}" for m in methods)
        progress.info("%10g %s", scale, scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", required=True)
    parser.add_argument("--demand", choices=["periods", "taz"], default="periods",
                        help="Numbered 15-minute OD files or total zone-derived demand split across periods.")
    parser.add_argument("--periods", type=int, default=4, help="Number of 15-minute demand periods (default: 4).")
    parser.add_argument("--scale", nargs="+", type=float, help="Demand multipliers (default: 1.0).")
    parser.add_argument("--methods", nargs="+", choices=METHOD_NAMES, help="Methods to compare (default: all three).")
    parser.add_argument("--period-dir", type=Path, help="Alternative directory for numbered OD files.")
    parser.add_argument("--release", choices=["start", "uniform", "wave"], default="uniform")
    parser.add_argument("--wave-seconds", type=int, default=180, help="Departure window at the end of each wave period.")
    parser.add_argument("--iterations", type=int, choices=range(1, 21), default=20, metavar="1..20",
                        help="Maximum number of DUA iterations (default: 20).")
    parser.add_argument("--kc", type=float, help="iGP critical density in vehicles per metre per lane.")
    parser.add_argument("--m", type=float, help="iGP link impedance exponent.")
    parser.add_argument("--output", type=Path, help="Run directory under log/ (default: log/NETWORK/evaluation).")
    parser.add_argument("--runs", type=Path, help="Recalculate AFE from saved comparison or standalone simulation logs.")
    parser.add_argument("--results", type=Path, help="Directory under log/ for a recalculation using --runs.")
    args = parser.parse_args()
    if args.periods < 1 or not 1 <= args.wave_seconds <= INTERVAL:
        parser.error("Use at least one period and a wave duration between 1 and 900 seconds.")
    if args.scale and any(not math.isfinite(scale) or scale <= 0 for scale in args.scale):
        parser.error("Demand scales must be positive and finite.")
    if args.period_dir and args.demand != "periods":
        parser.error("--period-dir applies to --demand periods.")
    if args.results and not args.runs:
        parser.error("--results applies to --runs. Use --output for a new simulation.")

    network = args.network
    period_dir = args.period_dir.resolve() if args.period_dir else None
    previous = {}
    if args.runs:
        runs = args.runs.resolve()
        if (runs / "runs").is_dir():
            runs = runs / "runs"
        previous = saved_settings(runs, network)
        for key, requested in (("scales", args.scale), ("methods", args.methods)):
            if requested and key in previous and not set(requested).issubset(previous[key]):
                parser.error(f"Available {key} in this run: {previous[key]}")
        if args.scale and len(args.scale) > 1 and (runs / "input/trips.xml").is_file():
            parser.error("This directory contains a single demand scale.")
        directory = new_run(args.results or args.output or LOG / network / "afe-recalculation")
        results = directory
    else:
        directory = new_run(args.output or LOG / network / "evaluation")
        runs, results = directory / "runs", directory / "afe"
    os.chdir(ROOT)
    start_log(directory)
    scales = list(dict.fromkeys(args.scale or previous.get("scales", [1.0])))
    methods = list(dict.fromkeys(args.methods or previous.get("methods", METHOD_NAMES)))
    if not args.runs:
        write_json(directory / "settings.json", dict(network=network, demand=args.demand, periods=args.periods,
                   scales=scales, methods=methods, release=args.release, wave_seconds=args.wave_seconds,
                   period_dir=str(period_dir) if period_dir else None, iterations=args.iterations, kc=args.kc, m=args.m))
        runs.mkdir()
        shutil.copyfile(ROOT / f"data/macro/{network}/{network}_link.csv", runs / f"{network}_link.csv")
        solver_flags = []
        for option, value in (("--kc", args.kc), ("--m", args.m)):
            if value is not None:
                solver_flags.extend([option, str(value)])
        for scale in scales:
            work = runs / scale_name(scale)
            progress.info("%s | demand %s x %g | %d periods", network, args.demand, scale, args.periods)
            prepare(work, network, args.periods, scale, period_dir, args.release, args.wave_seconds, solver_flags, args.demand)
            for method in methods:
                if method == "DUA":
                    run_dua(work, args.iterations, args.periods, network)
                else:
                    run_mmis(work, method, args.periods, network, solver_flags)
    summary = evaluate(runs, results, scales, network, methods)
    print_comparison(summary, scales, methods)
    progress.info("AFE tables: %s", results)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        if not progress.handlers:
            raise
        progress.exception("Evaluation stopped")
        raise SystemExit(1)
