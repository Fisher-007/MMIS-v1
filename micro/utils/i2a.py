import argparse
import csv
from pathlib import Path
import traci
import sumolib
import numpy as np
import pandas as pd
# from tqdm import tqdm


def collect_vehicles_perhour(traci, network, idx, work_dir):

    od = pd.read_csv(f"{work_dir}/../input/{network}_od_{idx + 1}.csv", header=None, names=["from", "to", "demand"])
    link = pd.read_csv(f"data/macro/{network}/{network}_link.csv", header=None, names=["id", "from", "to", "capacity", "fft", "fft1", "a", "b"])[["id", "from", "to"]].set_index("id")

    oris = []
    oris_in = []
    dess = []
    dess_in = []
    nums = []

    edg_ids = traci.edge.getIDList()
    for edg in edg_ids:
        veh_ids = traci.edge.getLastStepVehicleIDs(edg)
        # ori = traci.edge.getParameter(edg, "from")
        for veh in veh_ids:
            rou = traci.vehicle.getRouteID(veh)
            path = traci.route.getEdges(rou)
            des = path[-1]
            if ':' in edg:
                oris_in.append(edg[edg.find(':') + 1: edg.rfind('_')])
                dess_in.append(des)
            else:
                oris.append(edg)
                dess.append(des)
            nums.append(4) # int(1 * 60 / 15) veh/h

    print(oris_in)
    oris = list(link.loc[oris]["from"]) + oris_in
    dess = list(link.loc[dess]["to"]) + list(link.loc[dess_in]["to"])

    print(pd.DataFrame({"from": oris, "to": dess, "demand": nums}).head())
    new_od = pd.concat([od, pd.DataFrame({"from": oris, "to": dess, "demand": nums})], axis=0).reset_index(drop=True)
    print(new_od)
    new_od = new_od.groupby(by=["from", "to"], as_index=False).agg({"demand": "sum"})
    print(new_od)
    new_od.to_csv(work_dir + f"/{network}_od_{idx + 1}.csv", index=None, header=None)

    print(od)
    print(new_od)


def collect_vehicles_number(traci, network, period_idx, record_dir, work_dir, base, input_dir=None):
    filename = f"{network}_od_{period_idx + 1}.csv"
    rows = {}
    source = Path(input_dir) if input_dir is not None else Path(record_dir) / "input"
    with (source / filename).open(newline="") as f:
        for origin, destination, demand, additional, ids in csv.reader(f):
            rows[origin, destination] = [int(demand), ids.split()]

    if base == "node-based":
        with open(f"data/macro/{network}/{network}_link.csv", newline="") as f:
            endpoints = {row[0]: (row[1], row[2]) for row in csv.reader(f)}

    active = set(traci.vehicle.getIDList())
    loaded = traci.vehicle.getLoadedIDList()
    for vehicle_id in sorted(loaded):
        route = traci.vehicle.getRoute(vehicle_id)
        origin, destination = route[0], route[-1]
        if vehicle_id in active:
            index = traci.vehicle.getRouteIndex(vehicle_id)
            if traci.vehicle.getRoadID(vehicle_id).startswith(":"):
                # Inside a junction the outgoing normal edge is already committed.
                index += 1
            origin = route[index]
        if base == "node-based":
            origin, destination = endpoints[origin][0], endpoints[destination][1]
        row = rows.setdefault((origin, destination), [0, []])
        row[0] += 1
        row[1].append(vehicle_id)

    with (Path(work_dir) / filename).open("w", newline="") as f:
        writer = csv.writer(f)
        for (origin, destination), (demand, ids) in rows.items():
            writer.writerow([origin, destination, demand, len(ids), " ".join(ids)])
    print(f"Carried {len(loaded)} vehicles into period {period_idx + 1}")
