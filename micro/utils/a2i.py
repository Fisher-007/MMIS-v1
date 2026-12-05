import csv
import argparse
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path
from math import isclose
import xml.etree.ElementTree as ET

from .output import postprocess, sort_by_ids


class _PeriodColors(list):
    def __getitem__(self, period_index):
        if isinstance(period_index, int):
            period_index %= len(self)
        return super().__getitem__(period_index)


color_set = _PeriodColors(["1, 0, 0", "0, 1, 0", "0, 0, 1", "0, 1, 1",
                           "1, 1, 0", "1, 0, 1", "0, 0, 0", "1, 1, 1"])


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


def mmis_vehrou_generate(xml_file, od_file, path_file, out_file, period, vehicles, interval=900):
    # Period demand can vary. IDs count only newly introduced vehicles.
    starts = [0]
    prefix = Path(od_file).stem.rsplit("_", 1)[0]
    for idx in range(1, period):
        previous = Path(od_file).with_name(f"{prefix}_{idx}.csv")
        if previous.is_file():
            with previous.open(newline="") as f:
                new_count = sum(int(row[2]) - int(row[3]) for row in csv.reader(f))
        else:
            # Standalone callers can still supply a uniform count per period.
            new_count = vehicles
        starts.append(starts[-1] + new_count)
    next_id = starts[-1]

    paths = defaultdict(list)
    with open(path_file, newline="") as f:
        for origin, destination, edges, flow in csv.reader(f):
            if float(flow) > 0:
                paths[origin, destination].append((edges, float(flow)))

    tree = ET.parse(xml_file)
    root = tree.getroot()
    with open(od_file, newline="") as f:
        for origin, destination, demand, additional, ids in csv.reader(f):
            demand, additional = int(demand), int(additional)
            old_ids = ids.split()
            if len(old_ids) != additional or additional > demand:
                raise ValueError(f"Inconsistent carried vehicle IDs for {origin} to {destination}")
            choices = paths[origin, destination]
            if not isclose(sum(flow for _, flow in choices), demand, rel_tol=1e-5, abs_tol=1e-8):
                raise ValueError(f"Path flow does not sum to {demand} for {origin} to {destination}")
            counts = [int(flow) for _, flow in choices]
            remaining = demand - sum(counts)
            if not 0 <= remaining <= len(choices):
                raise ValueError(f"Assigned paths do not cover OD demand for {origin} to {destination}")
            # Largest remainders restore integer vehicle counts within each OD.
            order = sorted(range(len(choices)), key=lambda i: choices[i][1] - counts[i], reverse=True)
            for i in order[:remaining]:
                counts[i] += 1
            for (edges, _), count in zip(choices, counts):
                for _ in range(count):
                    if old_ids:
                        vehicle_id = old_ids.pop()
                        departure_period = bisect_right(starts, int(float(vehicle_id))) - 1
                    else:
                        vehicle_id = str(next_id)
                        next_id += 1
                        departure_period = period - 1
                    vehicle = ET.SubElement(root, "vehicle", id=vehicle_id, type="type1",
                                            depart=str(interval * departure_period),
                                            color=color_set[departure_period])
                    ET.SubElement(vehicle, "route", edges=edges)
    tree.write(out_file)
    sort_by_ids(out_file)
    postprocess(out_file)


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