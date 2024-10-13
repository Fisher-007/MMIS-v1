import argparse
import traci
import sumolib
import numpy as np
import pandas as pd
# from tqdm import tqdm


def collect_vehicles_perhour(traci, network, idx, work_dir):

    od = pd.read_csv(f"{work_dir}/../input/{network}_od_{idx + 1}.csv", header=None, names=["from", "to", "demand"])
    link = pd.read_csv("data/macro/{network}/{network}_link.csv", header=None, names=["id", "from", "to", "capacity", "fft", "fft1", "a", "b"])[["id", "from", "to"]].set_index("id")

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


def collect_vehicles_number(traci, network, period_idx, record_dir, work_dir, base):

    od = pd.read_csv(f"{record_dir}/input/{network}_od_{period_idx + 1}.csv", 
                     header=None, names=["from", "to", "demand", "additional", "ids"],
                     dtype={"from": str, "to": str, "demand": int, "additional": int, "ids": str}).replace(np.nan, '')

    oris = []
    oris_in = []
    dess = []
    dess_in = []
    nums = []
    ids = []

    veh_running_ids = set(traci.vehicle.getIDList())
    veh_loaded_ids = set(traci.vehicle.getLoadedIDList())
    veh_waiting_ids = veh_loaded_ids - veh_running_ids

    for veh in veh_waiting_ids:
        route = traci.vehicle.getRoute(veh)
        oris.append(route[0])
        dess.append(route[-1])
        nums.append(1)
        ids.append(veh)

    if base == "node-based":
        link = pd.read_csv(f"data/macro/{network}/{network}_link.csv", header=None, names=["id", "from", "to", "capacity", "fft", "fft1", "a", "b"])[["id", "from", "to"]].set_index("id")

        for veh in veh_running_ids:
            route = traci.vehicle.getRoute(veh)
            edg = route[traci.vehicle.getRouteIndex(veh)]
            if ':' in edg:
                oris_in.append(edg[edg.find(':') + 1: edg.rfind('_')])
                dess_in.append(route[-1])
            else:
                oris.append(edg)
                dess.append(route[-1])
            nums.append(1)
            ids.append(veh)
        
        print(f"{len(oris) + len(oris_in)} total vehicles collected")
        oris = list(link.loc[oris]["from"]) + oris_in
        dess = list(link.loc[dess]["to"]) + list(link.loc[dess_in]["to"])
    
    elif base == "link-based":
        connection = pd.read_csv(f"data/macro/{network}/{network}_connection_full.csv", header=None, names=["from", "to"]).set_index("from")

        for veh in veh_running_ids:
            route = traci.vehicle.getRoute(veh)
            edg = route[traci.vehicle.getRouteIndex(veh)]
            if ':' in edg:
                oris_in.append(edg)
                dess_in.append(route[-1])
            else:
                oris.append(edg)
                dess.append(route[-1])
            nums.append(1)
            ids.append(veh)

        for idx in range(len(oris_in)):
            while ':' in oris_in[idx]:
                oris_in[idx] = connection.loc[oris_in[idx]]["to"]

        print(f"{len(oris) + len(oris_in)} total vehicles collected")
        oris = oris + oris_in
        dess = dess + dess_in

    add_od = pd.DataFrame({"from": oris, "to": dess, "demand": nums, "additional": nums, "ids": ids})
    # print(add_od.head())

    for idx in add_od.index:
        new = od.loc[(od["from"] == add_od.loc[idx, "from"]) & (od["to"] == add_od.loc[idx, "to"]), :]
        assert len(new) < 2
        if len(new) > 0:
            od.loc[(od["from"] == add_od.loc[idx, "from"]) & (od["to"] == add_od.loc[idx, "to"]), "demand"] += add_od.loc[idx, "demand"]
            od.loc[(od["from"] == add_od.loc[idx, "from"]) & (od["to"] == add_od.loc[idx, "to"]), "additional"] += add_od.loc[idx, "additional"]
            od.loc[(od["from"] == add_od.loc[idx, "from"]) & (od["to"] == add_od.loc[idx, "to"]), "ids"] += (" " + add_od.loc[idx, "ids"])
        else:
            od.loc[len(od.index)] = add_od.loc[idx]
    
    print(f"New {len(od)} OD pairs generated, total {od['demand'].sum()} demand")
    # print(od.tail())
    od.to_csv(work_dir + f"/{network}_od_{period_idx + 1}.csv", index=None, header=None)