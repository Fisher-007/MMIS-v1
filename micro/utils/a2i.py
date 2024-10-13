import csv
import argparse
import numpy as np
import pandas as pd
import xml.etree.ElementTree as ET

from .output import postprocess, sort_by_ids


color_set = ["1, 0, 0", "0, 1, 0", "0, 0, 1", "0, 1, 1",
             "1, 1, 0", "1, 0, 1", "0, 0, 0", "1, 1, 1"]


def mmis_flowrou_generate(xml_file, csv_file, out_file, period):
    with open(csv_file, 'r') as f:
        reader = csv.reader(f)

        tree = ET.parse(xml_file)
        root = tree.getroot()

        counts = 0
        for row in reader:
            if int(float(row[3])) == 0:
                continue
            flow = ET.SubElement(root, "flow", {'id': f'{counts}', 
                                                'color': "1, 0, 0", 
                                                # color_set[period - 1] TODO: distinct from different periods
                                                'begin': '0', 
                                                'end': '900', 
                                                'vehsPerHour': f'{int(float(row[3]))}', 
                                                'type': 'type1'})
            route = ET.SubElement(flow, "route", {'edges': f'{row[2]}'})
            counts += 1
        tree.write(out_file)
        postprocess(out_file)
    print("Converted successfully!")


def mmis_vehrou_generate(xml_file, od_file, path_file, out_file, period, vehicles):
    od_record = pd.read_csv(od_file, header=None, names=["from", "to", "demand", "additional", "ids"],
                            dtype={"from": str, "to": str, "demand": str, "additional": str, "ids": str}).replace(np.nan, '')
    flow_remains = pd.DataFrame({"from": [], "to": [], "path": [], "flow": []})

    with open(path_file, 'r') as f:
        reader = csv.reader(f)

        tree = ET.parse(xml_file)
        root = tree.getroot()

        counts = 0
        for row in reader:

            if float(row[3]) == 0:
                continue

            record = od_record.loc[(od_record["from"] == row[0]) & (od_record["to"] == row[1]), :]
            assert len(record) == 1
            additional = int(record.iloc[0, 3])
            assert additional >= 0
            demand = int(record.iloc[0, 2]) - additional
            assert demand >= 0
            # assert demand + additional > 0  # 1, 1e-7
            ids = record.iloc[0, 4].split()

            assert demand + additional >= int(float(row[3]))

            vehflow = float(row[3])
            if vehflow > 0 and int(vehflow) == 0:
                flow_remains.loc[len(flow_remains)] = [row[0], row[1], row[2], vehflow]
            for i in range(int(float(row[3]))):
                if additional > 0:
                    _period = int(ids[-1]) // vehicles + 1
                    vehicle = ET.SubElement(root, "vehicle", {'id': ids[-1], 
                                                              'type': 'type1', 
                                                              'depart': str(900.00 * (_period - 1)),
                                                              'color': color_set[_period - 1]})
                    route = ET.SubElement(vehicle, "route", {'edges': f'{row[2]}'})
                    additional -= 1
                    ids.pop()
                
                elif demand > 0:
                    vehicle = ET.SubElement(root, "vehicle", {'id': f'{vehicles * (period - 1) + counts}', 
                                                              'type': 'type1', 
                                                              'depart': str(900.00 * (period - 1)),
                                                              'color': color_set[period - 1]})
                    route = ET.SubElement(vehicle, "route", {'edges': f'{row[2]}'})
                    counts += 1
                    demand -= 1

                vehflow -= 1
                if demand + additional > 0 and vehflow > 0 and int(vehflow) == 0:
                    flow_remains.loc[len(flow_remains)] = [row[0], row[1], row[2], vehflow]

            od_record.loc[(od_record["from"] == row[0]) & (od_record["to"] == row[1]), "additional"] = additional
            od_record.loc[(od_record["from"] == row[0]) & (od_record["to"] == row[1]), "demand"] = demand + additional
            od_record.loc[(od_record["from"] == row[0]) & (od_record["to"] == row[1]), "ids"] = " ".join(ids)

        if len(flow_remains.index) > 0:
            assert len(od_record[od_record["demand"] > 0]) > 0
            for idx in od_record[od_record["demand"] > 0].index:
                # assert od_record.loc[idx, "additional"] == 0
                ids = od_record.loc[idx, "ids"].split()
                for i in range(od_record.loc[idx, "additional"]):
                    _period = int(ids[-1]) // vehicles + 1
                    flow_idx = flow_remains.loc[(flow_remains["from"] == od_record.loc[idx, "from"]) & 
                                                (flow_remains["to"] == od_record.loc[idx, "to"]), "flow"].idxmax()
                    vehicle = ET.SubElement(root, "vehicle", {'id': ids[-1], 
                                                              'type': 'type1', 
                                                              'depart': str(900.00 * (_period - 1)),
                                                              'color': color_set[_period - 1]})
                    route = ET.SubElement(vehicle, "route", {'edges': f'{flow_remains.loc[flow_idx, "path"]}'})
                    flow_remains.loc[flow_idx, "flow"] -= 1
                    od_record.loc[idx, "demand"] -= 1
                    counts += 1
                    ids.pop()
                for i in range(od_record.loc[idx, "demand"]):
                    flow_idx = flow_remains.loc[(flow_remains["from"] == od_record.loc[idx, "from"]) & 
                                                (flow_remains["to"] == od_record.loc[idx, "to"]), "flow"].idxmax()
                    vehicle = ET.SubElement(root, "vehicle", {'id': f'{vehicles * (period - 1) + counts}', 
                                                              'type': 'type1', 
                                                              'depart': str(900.00 * (period - 1)),
                                                              'color': color_set[period - 1]})
                    route = ET.SubElement(vehicle, "route", {'edges': f'{flow_remains.loc[flow_idx, "path"]}'})
                    flow_remains.loc[flow_idx, "flow"] -= 1
                    counts += 1

        tree.write(out_file)
        sort_by_ids(out_file)
        postprocess(out_file)
    print("Converted successfully!")


def micro_trip_generate(xml_file, csv_file, out_file, period, base):
    tree = ET.parse(xml_file)
    root = tree.getroot()

    counts = 0
    for i in range(period):
        with open(csv_file + f"_{i + 1}.csv", 'r') as f:
            reader = csv.reader(f)
            for row in reader:
                for _ in range(int(row[2])):
                    if base == "node-based":
                        trip = ET.SubElement(root, "trip", {'id': f'{counts}',
                                                            'type': 'type1',
                                                            'depart': f"{i * 900}",
                                                            'color': color_set[i], 
                                                            'fromJunction': row[0],
                                                            'toJunction': row[1]})
                    elif base == "link-based":
                        trip = ET.SubElement(root, "trip", {'id': f'{counts}',
                                                            'type': 'type1',
                                                            'depart': f"{i * 900}",
                                                            'color': color_set[i], 
                                                            'from': row[0],
                                                            'to': row[1]})
                    counts += 1
    tree.write(out_file)
    postprocess(out_file)
    print("Converted successfully!")


def micro_flow_generate(xml_file, csv_file, out_file, period):
    tree = ET.parse(xml_file)
    root = tree.getroot()

    counts = 0
    for i in range(period):
        interval = ET.SubElement(root, "interval", {"begin": f"{i * 900}", "end": f"{(i + 1) * 900}"})
        with open(csv_file + f"_{i + 1}.csv", 'r') as f:
            reader = csv.reader(f)
            for row in reader:
                flow = ET.SubElement(interval, "flow", {'id': f'{counts}', 
                                                        'color': color_set[i], 
                                                        'fromJunction': row[0],
                                                        'toJunction': row[1],
                                                        'vehsPerHour': row[2], 
                                                        'type': 'type1'})
                counts += 1
    tree.write(out_file)
    postprocess(out_file)
    print("Converted successfully!")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', type=str, help='Simulation mode')
    parser.add_argument('--period', type=int, help='The number/index of periods')
    parser.add_argument('--vehicles', type=int, help='The number of vehicles in the periods')
    parser.add_argument('--T', type=str, help='SUMO .rou.xml/.trip.xml T file path')
    parser.add_argument('--record', type=str, help='new generated OD demand (for index)')
    parser.add_argument('--input', type=str, help='csv input path for macro-result/ods')
    parser.add_argument('--output', type=str, help='.rou.xml/.trip.xml output for SUMO')
    parser.add_argument('--work_dir', type=str, help='The path of output')
    args = parser.parse_args()

    xml_file = "data/sumo/" + args.T
    out_file = args.work_dir + "/" + args.output

    if args.mode == "mmis":
        csv_file = args.work_dir + "/" + args.input
        # mmis_flowrou_generate(xml_file, csv_file, out_file, args.period)
        od_file = args.work_dir + "/" + args.record
        mmis_vehrou_generate(xml_file, od_file, csv_file, out_file, args.period, args.vehicles)
    elif args.mode == "micro":
        csv_file = "log/input/" + args.input
        micro_trip_generate(xml_file, csv_file, out_file, args.period)