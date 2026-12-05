import os
import csv
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET


def get_length(shape):

    points = shape.split(" ")
    for i in range(len(points)):
        points[i] = [float(j) for j in points[i].split(",")]

    length = 0
    for l in range(len(points) - 1):
        length += ((points[l + 1][0] - points[l][0])**2 + (points[l + 1][1] - points[l][1])**2)**0.5

    return round(length, 2)


def get_capacity(num_lines):
    fHV = 1
    fp = 1
    ff = 1
    return 3600 * float(num_lines) * fHV * fp * ff


def convert_xml_to_csv(xml_file, csv_file1, csv_file2, csv_file3, include_unrestricted=False):
    with open(csv_file1, 'w', newline='') as f1, open(csv_file2, 'w', newline='') as f2, open(csv_file3, 'w', newline='') as f3:
        writer1 = csv.writer(f1)
        writer2 = csv.writer(f2)
        writer3 = csv.writer(f3)

        tree = ET.parse(xml_file)
        root = tree.getroot()

        vehicle_lanes = {}

        for edge in root.iter('edge'):
            if edge.attrib.get("function") != None:
                continue

            lanes = edge.findall('lane')
            vehicle_lane = []
            for lane in lanes:
                allow = lane.get("allow")
                permitted = allow is None or "all" in allow.split() or "passenger" in allow.split()
                denied = lane.get("disallow", "").split()
                annotated = allow is not None or lane.get("disallow") is not None
                vehicle_lane.append((annotated or include_unrestricted) and permitted
                                    and "passenger" not in denied and "all" not in denied)
            if not any(vehicle_lane):
                continue

            edge_id = str(edge.attrib.get('id'))
            edge_from = str(edge.attrib.get('from'))
            edge_to = str(edge.attrib.get('to'))

            speed = float(edge.attrib.get('speed')) if edge.attrib.get('speed') is not None else float(edge[0].attrib.get('speed'))
            length = get_length(edge.attrib.get('shape')) if edge.attrib.get('shape') is not None else get_length(edge[0].attrib.get('shape'))
            edg_fft = length / speed  # seconds, also used by CIF junction delays
            
            vehicle_lane = [1 if v else 0 for v in vehicle_lane]
            edg_capacity = get_capacity(sum(vehicle_lane))

            vehicle_lanes[edge_id] = vehicle_lane

            writer1.writerow([edge_id, edge_from, edge_to, edg_capacity, length, edg_fft, 0.15, 4])

        if not vehicle_lanes:
            raise ValueError("No passenger links found. For lanes without vehicle-class attributes, "
                             "rerun with --include-unrestricted.")

        for node in root.iter('junction'):
            if node.attrib.get("type") == "internal":
                continue
            node_id = node.attrib.get('id')
            node_x = node.attrib.get('x')
            node_y = node.attrib.get('y')

            writer2.writerow([node_id, node_x, node_y])

        tls_set = {}
        for tls in root.iter('tlLogic'):
            tls_set[tls.attrib.get('id')] = tls

        for connection in root.iter('connection'):
            from_id = connection.attrib.get('from')
            to_id = connection.attrib.get('to')
            from_lane = connection.attrib.get('fromLane')
            to_lane = connection.attrib.get('toLane')

            if from_id not in vehicle_lanes or to_id not in vehicle_lanes:
                continue
            if vehicle_lanes[from_id][int(from_lane)] * vehicle_lanes[to_id][int(to_lane)] == 0:
                continue

            if connection.attrib.get('tl') is None:
                priority = connection.attrib.get('state')
                assert priority in ['=', 'm', 'M'], f"Wrong state {priority} in {connection.attrib.get('id')}"
                writer3.writerow([from_id, to_id, 0, 1 if priority == 'M' else 0])
            else:
                tls = tls_set[connection.attrib.get('tl')]
                idx = int(connection.attrib.get('linkIndex'))
                r = 0
                c = 0
                lights = tls.findall('phase')
                for light in lights:
                    c += float(light.attrib['duration'])
                    if light.attrib.get('state')[idx] == 'r':
                        r += float(light.attrib['duration'])
                writer3.writerow([from_id, to_id, 1, r, c])


    print("Converted successfully!")


def convert_xml_to_csv2(xml_file, csv_file):
    with open(csv_file, 'w', newline='') as f:
        writer = csv.writer(f)

        tree = ET.parse(xml_file)
        root = tree.getroot()

        for connection in root.iter('connection'):
            from_id = connection.attrib.get('from')
            to_id = connection.attrib.get('to')

            writer.writerow([from_id, to_id])

    print("Converted successfully!")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()

    parser.add_argument('--input-dir', type=str, default="data/sumo", help='Input folder')
    parser.add_argument('--output-dir', type=str, default="data/macro", help='Output folder')
    parser.add_argument('--net', type=str, default="suzhou", help='network name')

    parser.add_argument('--include-unrestricted', action='store_true',
                        help='Include lanes without vehicle-class attributes (allowed by SUMO).')
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    xml_file = input_dir / f"{args.net}.net.xml"
    if not xml_file.is_file():
        xml_file = input_dir / args.net / xml_file.name
    if Path(args.output_dir).resolve() == Path("data/macro").resolve():
        args.output_dir = os.path.join(args.output_dir, args.net)
    os.makedirs(args.output_dir, exist_ok=True)
    csv_file1 = os.path.join(args.output_dir, f"{args.net}_link.csv")
    csv_file2 = os.path.join(args.output_dir, f"{args.net}_node.csv")
    csv_file3 = os.path.join(args.output_dir, f"{args.net}_connection.csv")
    csv_file4 = os.path.join(args.output_dir, f"{args.net}_connection_full.csv")

    convert_xml_to_csv(xml_file, csv_file1, csv_file2, csv_file3, args.include_unrestricted)
    convert_xml_to_csv2(xml_file, csv_file4)
