import os
import argparse
import pandas as pd
from lxml import etree
import xml.etree.ElementTree as ET


def postprocess(output_file):
    tree = etree.parse(output_file)
    root = tree.getroot()

    etree.indent(root, space="	")
    formatted_xml_str = etree.tostring(root, pretty_print=True, encoding='utf-8')

    with open(output_file, 'wb') as f:
        f.write(formatted_xml_str)


def sort_by_ids(output_file):
    tree = ET.parse(output_file)
    root = tree.getroot()

    new_root = ET.Element('routes')

    vtype_element = root.find('vType')
    new_root.append(vtype_element)

    vehicles = root.findall('vehicle')
    sorted_vehicles = sorted(vehicles, key=lambda x: float(x.attrib['depart']))
    for vehicle in sorted_vehicles:
        new_root.append(vehicle)

    new_tree = ET.ElementTree(new_root)
    new_tree.write(output_file)


def generate_summary(period, work_dir):
    trees = [ET.parse(work_dir + f"/summary_{idx}.xml") for idx in range(1, period + 1)]
    roots = [tree.getroot() for tree in trees]

    root = roots[0]
    steps = root.findall(".//step")
    last_step = {"time": steps[-1].get("time"),
                 "loaded": steps[-1].get("loaded"),
                 "inserted": steps[-1].get("inserted"),
                 "running": steps[-1].get("running"),
                 "waiting": steps[-1].get("waiting"), # TODO: fix the bug
                 "ended": steps[-1].get("ended"),
                 "arrived": steps[-1].get("arrived")}

    for idx in range(1, period):
        for step in roots[idx].iter('step'):
            if step is not None:
                step = ET.SubElement(root, "step", {"time": f'{float(last_step["time"]) + float(step.attrib.get("time")) + 1}',
                                                    "loaded": f'{int(last_step["arrived"]) + int(step.attrib.get("loaded"))}', 
                                                    "inserted": step.attrib.get("inserted"), 
                                                    "running": step.attrib.get("running"), 
                                                    "waiting": step.attrib.get("waiting"), 
                                                    "ended": f'{int(last_step["ended"]) + int(step.attrib.get("ended"))}', 
                                                    "arrived": f'{int(last_step["arrived"]) + int(step.attrib.get("arrived"))}', 
                                                    "collisions": step.attrib.get("collisions"),
                                                    "teleports": step.attrib.get("teleports"),
                                                    "halting": step.attrib.get("halting"),
                                                    "stopped": step.attrib.get("stopped"),
                                                    "meanWaitingTime": step.attrib.get("meanWaitingTime"),
                                                    "meanTravelTime": step.attrib.get("meanTravelTime"),
                                                    "meanSpeed": step.attrib.get("meanSpeed"),
                                                    "meanSpeedRelative": step.attrib.get("meanSpeedRelative"),
                                                    "duration": step.attrib.get("duration")})
            else:
                print(f"No step elements found in file")
        steps = root.findall(".//step")
        last_step = {"time": steps[-1].get("time"),
                    "loaded": steps[-1].get("loaded"),
                    "inserted": steps[-1].get("inserted"),
                    "running": steps[-1].get("running"),
                    "waiting": steps[-1].get("waiting"),
                    "ended": steps[-1].get("ended"),
                    "arrived": steps[-1].get("arrived")}
    
    trees[0].write(work_dir + "/summary.xml")
    postprocess(work_dir + "/summary.xml")


def concat_summary(period, work_dir):
    trees = [ET.parse(work_dir + f"/summary_{idx}.xml") for idx in range(1, period + 1)]
    roots = [tree.getroot() for tree in trees]

    summary_root = ET.Element('summary')
    summary_root.set('xmlns:xsi', 'http://www.w3.org/2001/XMLSchema-instance')
    summary_root.set('xsi:noNamespaceSchemaLocation', 'http://sumo.dlr.de/xsd/summary_file.xsd')

    for root in roots:
        for step in root.iter('step'):
            summary_root.append(step)

    summary_tree = ET.ElementTree(summary_root)
    summary_tree.write(work_dir + "/summary.xml", encoding='utf-8', xml_declaration=True)
    postprocess(work_dir + "/summary.xml")


def generate_route(network, period, work_dir):
    root = ET.Element('routes')

    trees_rou = [ET.parse(work_dir + f"/{network}.rou_{i}.xml") for i in range(1, period + 1)]
    roots_rou = [tree_rou.getroot() for tree_rou in trees_rou]

    vtype = roots_rou[0].find('./vType')
    root.append(vtype)

    for idx, root_rou in enumerate(roots_rou):
        for vehicle in root_rou.iter('vehicle'):
            if float(vehicle.attrib.get('depart')) == 900 * idx:
                root.append(vehicle)

    tree = ET.ElementTree(root)
    tree.write(work_dir + f"/{network}.rou.xml", encoding='utf-8', xml_declaration=True)
    postprocess(work_dir + f"/{network}.rou.xml")


def save_macro_state(macro_state, work_dir, period_idx=-1):
    if period_idx == -1:
        save_path = work_dir + f"/macro_output.csv"
    else:
        save_path = work_dir + f"/macro_output_{period_idx}.csv"
    data = pd.DataFrame({"ID": [], "counts": [], "TT": []})
    for edgeID in macro_state.keys():
        vehicle_num = sum(macro_state[edgeID][0]) / len(macro_state[edgeID][0])
        travel_time = sum(macro_state[edgeID][1]) / len(macro_state[edgeID][1])
        data.loc[len(data.index)] = [edgeID, vehicle_num, travel_time]
    data.to_csv(save_path, index=False, header=None)

    if period_idx == -1:
        for edgeID in macro_state.keys():
            edge_path = work_dir + f"/RCF/link_{edgeID}.csv"
            edge = pd.DataFrame({"VehNum": macro_state[edgeID][0], "TT": macro_state[edgeID][1]})
            edge.to_csv(edge_path, index=False, header=None)
    else:
        for edgeID in macro_state.keys():
            edge_path = work_dir + f"/RCF/link_{edgeID}_{period_idx}.csv"
            edge = pd.DataFrame({"VehNum": macro_state[edgeID][0], "TT": macro_state[edgeID][1]})
            edge.to_csv(edge_path, index=False, header=None)


def generate_eval_info(network, work_dir, freq, idx=None):
    link_file = f"data/macro/{network}/{network}_link.csv"
    output_file = f"{work_dir}/{network}.info.xml"

    if idx is None:
        suffix = f""
    else:
        suffix = f"_{idx}"

    link = pd.read_csv(link_file, header=None, names=["id", "from", "to", "capacity", "fft", "fft2", "a", "b"], dtype={"id": str})
    
    root = ET.Element('additional')

    for edge_id in link["id"]:
        ET.SubElement(root, "edgeData", {"id": edge_id, "period": f"{freq}", "excludeEmpty": "defaults", 
                                         "edges": edge_id, "file": f"samples/freq{freq}/link_{edge_id}{suffix}.xml"})

    tree = ET.ElementTree(root)
    tree.write(output_file)
    postprocess(output_file)


def concat_sample_mmis(network, work_dir, freq):
    link_file = f"data/macro/{network}/{network}_link.csv"
    folder_path = work_dir + f"/samples/freq{freq}"
    link = pd.read_csv(link_file, header=None, index_col=0)

    data = {}
    for file_name in os.listdir(folder_path):
        idx = int(file_name.split(".xml")[0].split("_")[-1])
        linkID = file_name.split(".xml")[0][5: -2]
        path = os.path.join(folder_path, file_name)

        if idx not in data.keys():
            data[idx] = pd.DataFrame({"ID": [], "counts": [], "TT": []})

        tree = ET.parse(path)
        root = tree.getroot()
        
        N = []
        TT = []
        for interval in root.iter("interval"):
            edges = interval.findall("edge")
            assert len(edges) == 1
            edge = edges[0]

            if edge.attrib.get("density") is None:
                num = 0
            else:
                num = float(edge.attrib.get("density")) * link.loc[linkID, 4] / 1000
            N.append(num)
            TT.append(float(edge.attrib.get("traveltime")))
        
        if len(N) > 0:
            data[idx].loc[len(data[idx])] = [linkID, round(sum(N) / len(N), 3), round(sum(TT) / len(TT), 3)]

    for idx in data.keys():
        assert len(data[idx]) == len(link)
        data[idx].to_csv(work_dir + f"/macro_output_freq{freq}_{idx}.csv", index=False, header=None)


def concat_sample_micro(network, work_dir, freq):
    link_file = f"data/macro/{network}/{network}_link.csv"
    folder_path = work_dir + f"/samples/freq{freq}"
    link = pd.read_csv(link_file, header=None, index_col=0)

    data = pd.DataFrame({"ID": [], "counts": [], "TT": []})

    for file_name in os.listdir(folder_path):
        linkID = file_name.split(".xml")[0][5: ]
        path = os.path.join(folder_path, file_name)

        tree = ET.parse(path)
        root = tree.getroot()
        
        N = []
        TT = []
        for interval in root.iter("interval"):
            edges = interval.findall("edge")
            assert len(edges) == 1
            edge = edges[0]

            if edge.attrib.get("density") is None:
                num = 0
            else:
                num = float(edge.attrib.get("density")) * link.loc[linkID, 4] / 1000
            N.append(num)
            TT.append(float(edge.attrib.get("traveltime")))
        
        if len(N) > 0:
            data.loc[len(data)] = [linkID, round(sum(N) / len(N), 3), round(sum(TT) / len(TT), 3)]

    assert len(data) == len(link)
    data.to_csv(work_dir + f"/macro_output_freq{freq}.csv", index=False, header=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--period', type=int, help='The number/index of periods')
    parser.add_argument('--work_dir', type=str, help='The path of output')
    args = parser.parse_args()

    generate_summary(args.period, args.work_dir)