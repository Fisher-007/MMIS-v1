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


def generate_random_input(period, pairs, work_dir, network, base):

    full_od_file = os.path.join(demand_dir, network, base, f"{network}_od_verified.csv")
    od_full = pd.read_csv(full_od_file, header=None, names=["from", "to", "demand"], low_memory=False)
    print(od_full.head())

    for idx in range(1, period + 1):
        od_file = work_dir + f"/{network}_od_{idx}.csv"
        N = pairs

        od = od_full.sample(n=N, random_state=7)

        od.to_csv(od_file, index=False, header=False)
        print(pd.read_csv(od_file).head())


def generate_rule_input(mode, period, pairs, num, work_dir, network, base):

    N = int(pairs) * int(num)

    od_file = os.path.join(demand_dir, network, base, mode, f"{network}_od.csv")
    od = pd.read_csv(od_file, header=None, names=["from", "to", "demand", "additional", "ids"]).replace(np.nan, '')
    
    od["demand"] = 1

    od = pd.concat([od for _ in range(int(num))]).reset_index(drop=True)
    od = od.sample(frac=1, random_state=777).reset_index(drop=True)

    for idx in range(1, period + 1):
        output_od_file = work_dir + f"/{network}_od_{idx}.csv"

        # od_selected = od.loc[int(N * (idx - 1) / period): int(N * idx / period)]
        od_selected = od.sample(n=int(N/4), random_state=idx)

        od_selected = od_selected.groupby(by=["from", "to"], as_index=False).agg({"demand": "sum"})
        od_selected["additional"] = 0
        od_selected["ids"] = ""

        od_selected.to_csv(output_od_file, index=False, header=False)

        print(f"Successfully initial the OD file: {od_file}")

    return N


def generate_taz_input_v2(mode, period, pairs, num, work_dir, network, base):

    od_file = os.path.join(demand_dir, network, base, mode, f"{network}_od.csv")
    od = pd.read_csv(od_file, header=None, names=["from", "to", "demand", "additional", "ids"]).replace(np.nan, '')

    od["demand"] = od["demand"] * num
    expanded_od = pd.DataFrame({"from": [], "to": [], "demand": []})
    for idx in od.index:
        for _ in range(int(od.loc[idx, "demand"])):
            expanded_od.loc[len(expanded_od)] = {"from": od.loc[idx, "from"], "to": od.loc[idx, "to"], "demand": 1}
    expanded_od = expanded_od.sample(frac=1, random_state=777).reset_index(drop=True)

    N = len(expanded_od)

    for idx in range(1, period + 1):
        output_od_file = work_dir + f"/{network}_od_{idx}.csv"

        od_selected = expanded_od.loc[int(N * (idx - 1) / period): int(N * idx / period)]

        od_selected = od_selected.groupby(by=["from", "to"], as_index=False).agg({"demand": "sum"})
        od_selected["additional"] = 0
        od_selected["ids"] = ""

        od_selected.to_csv(output_od_file, index=False, header=False)

        print(f"Successfully initial the OD file: {od_file}")
    
    return N


def generate_input(mode, period, pairs, num, work_dir, network, base):
    if mode == "taz":
        return generate_taz_input_v2(mode, period, pairs, num, work_dir, network, base)
    elif mode == "random":
        generate_random_input(period, pairs, work_dir, network, base)
    elif mode == "rule":
        return generate_rule_input(mode, period, pairs, num, work_dir, network, base)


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

    if args.mode == "taz":
        generate_taz_input_v2(args.mode, args.period, args.pairs, args.num, args.work_dir, args.network, args.base)
    elif args.mode == "random":
        generate_random_input(args.period, args.pairs, args.work_dir, args.network, args.base)
    elif args.mode == "rule":
        generate_rule_input(args.mode, args.period, args.pairs, args.num, args.work_dir, args.network, args.base)