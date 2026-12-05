import argparse
import os
import numpy as np
import pandas as pd
import random
import xml.etree.ElementTree as ET


demand_dir = "data/demand"


def generate_node_od(network, base, method):
    candidate = {"from": ["7499893777", "566834141", "4462314047", "566834143", "5197536796", "833667868", 
                        "7502572073", "566834135", "4508902072", "5398292414", "566834125", "5398296557",
                        "7502612583", "4616290762", "J4", "5867471760", "5867471749", "J0",
                        "4984158010", "1968260369", "4198992218",
                        "5139744478", "5139744495", "4095734703", "3023686574", "3023686576", "5868813703",
                        "5245311476", "4508903454", "7745754943", "5398296529"],
                "to":   ["1968284998", "566834141", "4462314047", "566834143", "265588154", "566834132", 
                        "7502572073", "4199012310", "4508902072", "5398292414", "4198991656", "5398296557",
                        "7502631685", "4616290759", "J4", "4706248769", "5543235201", "5867471760",
                        "5867471749", "J0", "2985537829", "1968260369", "566834106",
                        "5139744478", "5139744495", "566899865", "gneJ339", "3023686574", "3023686576",
                        "5868813703", "5245311476", "4508903454", "4508903734", "7745754943", "5398296529",
                        "3212055599"]}

    from_node = pd.DataFrame({"from": candidate["from"]})
    to_node = pd.DataFrame({"to": candidate["to"]})
    from_node["demand"] = 1
    to_node["demand"] = 1

    OD = pd.merge(from_node, to_node, on="demand")
    OD.loc[OD["from"] == OD["to"], "demand"] = 0
    print(OD.head())

    verified = pd.read_csv(os.path.join(demand_dir, network, base, f"{network}_od_verified.csv"), header=None, names=["from", "to", "demand"], dtype={"from": str, "to": str, "demand": int})
    print(OD[OD["from"] == "J4"])
    print(verified[verified["from"] == "J4"])

    print(f"Total OD collected: {len(OD)}")
    print(f"Total OD verified: {len(verified)}")
    # lookup = set(zip(verified["from"], verified["to"]))
    # filtered_OD = OD[OD.apply(lambda row: (row['from'], row['to']) in lookup, axis=1)]
    filtered_OD = OD.merge(verified[["from", "to"]], on=['from', 'to'], how='inner')
    print(f"Total OD generated: {len(filtered_OD)}")

    filtered_OD[["from", "to", "demand"]].to_csv(os.path.join(demand_dir, network, base, method, f"{network}_od.csv"), index=None, header=None)


def generate_link_od(network, base, method):
    candidate = {"from": ["7499893777", "566834141", "4462314047", "566834143", "5197536796", "833667868", 
                        "7502572073", "566834135", "4508902072", "5398292414", "566834125", "5398296557",
                        "7502612583", "4616290762", "J4", "5867471760", "5867471749", "J0",
                        "4984158010", "1968260369", "4198992218",
                        "5139744478", "5139744495", "4095734703", "3023686574", "3023686576", "5868813703",
                        "5245311476", "4508903454", "7745754943", "5398296529"],
                "to":   ["1968284998", "566834141", "4462314047", "566834143", "265588154", "566834132", 
                        "7502572073", "4199012310", "4508902072", "5398292414", "4198991656", "5398296557",
                        "7502631685", "4616290759", "J4", "4706248769", "5543235201", "5867471760",
                        "5867471749", "J0", "2985537829", "1968260369", "566834106",
                        "5139744478", "5139744495", "566899865", "gneJ339", "3023686574", "3023686576",
                        "5868813703", "5245311476", "4508903454", "4508903734", "7745754943", "5398296529",
                        "3212055599"]}

    link = pd.read_csv(f"data/macro/{network}/{network}_link.csv", header=None)[[0, 1, 2]].rename(columns={0: "id", 1: "from", 2: "to"})

    from_link = []
    for node in candidate["from"]:
        from_link += list(link.loc[link["from"] == node, "id"])
    from_link = pd.DataFrame({"from": from_link})
    from_link["demand"] = 1

    to_link = []
    for node in candidate["to"]:
        to_link += list(link.loc[link["to"] == node, "id"])
    to_link = pd.DataFrame({"to": to_link})
    to_link["demand"] = 1

    OD = pd.merge(from_link, to_link, on="demand")
    OD.loc[OD["from"] == OD["to"], "demand"] = 0
    print(OD.head())

    verified = pd.read_csv(os.path.join(demand_dir, network, base, f"{network}_od_verified.csv"), header=None, names=["from", "to", "demand"], dtype={"from": str, "to": str, "demand": int})

    print(f"Total OD collected: {len(OD)}")
    print(f"Total OD verified: {len(verified)}")
    # lookup = set(zip(verified["from"], verified["to"]))
    # filtered_OD = OD[OD.apply(lambda row: (row['from'], row['to']) in lookup, axis=1)]
    filtered_OD = OD.merge(verified[["from", "to"]], on=['from', 'to'], how='inner')
    print(f"Total OD generated: {len(filtered_OD)}")

    filtered_OD[["from", "to", "demand"]].to_csv(os.path.join(demand_dir, network, base, method, f"{network}_od.csv"), index=None, header=None)


def generate_taz_od(network, base, method):
    full_od_file = os.path.join(f"data/sumo/{network}/od.rou.xml")
    full_od_tree = ET.parse(full_od_file)
    full_od_root = full_od_tree.getroot()

    demand = pd.DataFrame({"from": [], "to": [], "num": []})

    data = {}
    routes = full_od_root.findall("./vehicle/route")
    for route in routes:
        edges = route.attrib.get("edges").split(" ")
        key = f"{edges[0]} {edges[-1]}"
        if key in data.keys():
            data[key] += 1
        else:
            data[key] = 1
    
    for key, value in data.items():
        from_edge, to_edge = key.split(" ")
        demand.loc[len(demand)] = {"from": from_edge, "to": to_edge, "num": value}

    # check connection
    verified = pd.read_csv(os.path.join(demand_dir, network, base, f"{network}_od_verified.csv"), header=None, names=["from", "to", "demand"], dtype={"from": str, "to": str, "demand": int})

    print(f"Total OD collected: {len(demand)}")
    print(f"Total OD verified: {len(verified)}")
    filtered_OD = demand.merge(verified[["from", "to"]], on=['from', 'to'], how='inner')
    print(f"Total OD generated: {len(filtered_OD)}")

    filtered_OD[["from", "to", "num"]].to_csv(os.path.join(demand_dir, network, base, method, f"{network}_od.csv"), index=None, header=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()

    parser.add_argument('--network', type=str, default='suzhou', help='The network used')
    parser.add_argument('--base', type=str, default='link-based', help='Type of the origin and destination')
    parser.add_argument('--method', type=str, default='rule', help='Demand data source')

    args = parser.parse_args()

    os.system(f"mkdir -p {os.path.join(demand_dir, args.network, args.base, args.method)}")

    if args.method == "rule":
        if args.base == "node-based":
            generate_node_od(args.network, args.base, args.method)
        elif args.base == "link-based":
            generate_link_od(args.network, args.base, args.method)
    elif args.method == "taz":
        generate_taz_od(args.network, args.base, args.method)