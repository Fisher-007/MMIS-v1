import argparse
import os
import csv
import random
import numpy as np
import pandas as pd
import xml.etree.ElementTree as ET


demand_dir = "data/demand"


def generate_taz_input(period, pairs, num, work_dir, network, base):

    full_od_file = os.path.join(demand_dir, network, base, "suzhou.flow.xml")
    full_od_tree = ET.parse(full_od_file)
    full_od_root = full_od_tree.getroot()

    N = pairs
    random.seed(7)

    od_pairs = full_od_root.findall("./interval/flow")
    od_pairs_selected_all = random.sample(od_pairs, N)

    for idx in range(1, period + 1):
        od_file = work_dir + f"/suzhou_od_{idx}.csv"

        od_pairs_selected = od_pairs_selected_all[int(N * (idx - 1) / period): int(N * idx / period)]
        
        with open(od_file, 'w', newline='') as f:
            writer = csv.writer(f)
            for od in od_pairs_selected:
                # [from, to, demand, additional, add_ids] int(od.attrib["vehsPerHour"])=1 for this od dataset
                writer.writerow([od.attrib["fromJunction"], od.attrib["toJunction"], num])
        
        od = pd.read_csv(od_file, header=None, names=["from", "to", "demand", "additional", "ids"]).replace(np.nan, '')
        od = od.groupby(by=["from", "to"], as_index=False).agg({"demand": "sum"})
        od["additional"] = 0
        od["ids"] = ""
        od.to_csv(od_file, index=False, header=False)

        print(f"Successfully initial the OD file: {od_file}")


def write_period_od(table, work_dir, network, period):
    table = table.groupby(["from", "to"], as_index=False)["demand"].sum()
    table["additional"] = 0
    table["ids"] = ""
    filename = os.path.join(work_dir, f"{network}_od_{period}.csv")
    table.to_csv(filename, header=False, index=False)
    return int(table["demand"].sum())


def read_demand(filename):
    return pd.read_csv(filename, header=None, usecols=[0, 1, 2],
                       names=["from", "to", "demand"], dtype={"from": str, "to": str},
                       keep_default_na=False)


def generate_random_input(period, pairs, work_dir, network, base):
    filename = os.path.join(demand_dir, network, base, f"{network}_od_verified.csv")
    candidates = read_demand(filename)
    total = 0
    for idx in range(1, period + 1):
        selected = candidates.sample(n=pairs, random_state=7)
        total += write_period_od(selected, work_dir, network, idx)
    return total


def generate_rule_input(mode, period, pairs, num, work_dir, network, base):
    total = int(pairs) * int(num)
    filename = os.path.join(demand_dir, network, base, mode, f"{network}_od.csv")
    candidates = read_demand(filename)
    candidates["demand"] = 1
    candidates = pd.concat([candidates] * int(num), ignore_index=True)
    candidates = candidates.sample(frac=1, random_state=777).reset_index(drop=True)
    for i in range(period):
        count = total * (i + 1) // period - total * i // period
        selected = candidates.sample(n=count, random_state=i + 1)
        write_period_od(selected, work_dir, network, i + 1)
    return total


def generate_taz_input_v2(mode, period, pairs, num, work_dir, network, base):
    filename = os.path.join(demand_dir, network, base, mode, f"{network}_od.csv")
    demand = read_demand(filename)
    trips = demand.loc[demand.index.repeat((demand["demand"] * num).astype(int))].copy()
    trips["demand"] = 1
    trips = trips.sample(frac=1, random_state=777).reset_index(drop=True)
    for i in range(period):
        selected = trips.iloc[len(trips) * i // period : len(trips) * (i + 1) // period]
        write_period_od(selected, work_dir, network, i + 1)
    return len(trips)


def generate_input(mode, period, pairs, num, work_dir, network, base, period_dir=None):
    if mode == "periods":
        total = 0
        directory = period_dir or os.path.join(demand_dir, network, base, mode)
        for idx in range(1, period + 1):
            filename = os.path.join(directory, f"{network}_od_{idx}.csv")
            demand = read_demand(filename)
            demand["demand"] = (demand["demand"] * num).astype(int)
            total += write_period_od(demand, work_dir, network, idx)
        return total
    if mode == "taz":
        return generate_taz_input_v2(mode, period, pairs, num, work_dir, network, base)
    if mode == "random":
        return generate_random_input(period, pairs, work_dir, network, base)
    if mode == "rule":
        return generate_rule_input(mode, period, pairs, num, work_dir, network, base)
    raise ValueError(f"Unknown demand method {mode}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()

    parser.add_argument('--mode', type=str, help='Mode for od generation')
    parser.add_argument('--period', type=int, help='Period numbers')
    parser.add_argument('--pairs', type=int, help='The number of OD pairs')

    parser.add_argument('--num', type=float, default=-1, help='The number of vehicles for each pair')
    parser.add_argument('--work_dir', type=str, default='data/demand', help='The path of output')

    parser.add_argument('--network', type=str, default='suzhou', help='The network used')
    parser.add_argument('--base', type=str, default='link-based', help='Type of the origin and destination')

    args = parser.parse_args()

    generate_input(args.mode, args.period, args.pairs, args.num, args.work_dir, args.network, args.base)
