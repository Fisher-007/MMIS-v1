import argparse
import os
import pandas as pd


def get_node_od(network, od_file):
    node_file = f"data/macro/{network}/{network}_node.csv"

    node1 = pd.read_csv(node_file, header=None, names=["from", "x1", "y1"], dtype={"from": str})
    node2 = pd.read_csv(node_file, header=None, names=["to", "x2", "y2"], dtype={"to": str})

    od_full = pd.merge(node1.assign(key=1), node2.assign(key=1), on='key').drop(['key', "x1", "x2", "y1", "y2"], axis=1)
    od_full["demand"] = 100
    print(od_full)

    od_full.to_csv(od_file, index=False, header=False)
    print(pd.read_csv(od_file).head())


def get_link_od(network, od_file):
    link_file = f"data/macro/{network}/{network}_link.csv"

    link1 = pd.read_csv(link_file, header=None, dtype={0: str})[[0, 1]].rename(columns={0: "from", 1: "temp1"})
    link2 = pd.read_csv(link_file, header=None, dtype={0: str})[[0, 1]].rename(columns={0: "to", 1: "temp2"})

    od_full = pd.merge(link1.assign(key=1), link2.assign(key=1), on='key').drop(['key', "temp1", "temp2"], axis=1)
    od_full["demand"] = 100

    od_full.to_csv(od_file, index=False, header=False)
    print(pd.read_csv(od_file).head())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()

    parser.add_argument('--network', type=str, default='suzhou', help='The network used')
    parser.add_argument('--base', type=str, default='link-based', help='Type of the origin and destination')

    args = parser.parse_args()

    demand_dir = "data/demand"
    od_file = os.path.join(demand_dir, args.network, args.base, f"{args.network}_od_all.csv")
    os.system(f"mkdir -p {os.path.join(demand_dir, args.network, args.base)}")

    if args.base == "node-based":
        get_node_od(args.network, od_file)
    elif args.base == "link-based":
        get_link_od(args.network, od_file)