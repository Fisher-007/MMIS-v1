import argparse
import traci
import sumolib
import numpy as np
import pandas as pd
import xml.etree.ElementTree as ET


def reset_route_remains(traci, rou_file, curr_color):
    tree = ET.parse(rou_file)
    root = tree.getroot()

    counts = 0
    err_counts = 0
    for vehicle in root.iter('vehicle'):
        counts += 1
        if vehicle.attrib.get('color') == curr_color:
            continue

        try:
            route = vehicle.findall('route')[0]
            traci.vehicle.setRoute(vehicle.attrib.get('id'), route.attrib.get('edges').split())
        except:
            err_counts += 1
            continue
    
    print(f"Total error is {err_counts / counts * 100}%")


def init_macro_state(traci):
    macro_state = {}
    edgeIDs = traci.edge.getIDList()
    for edgeID in edgeIDs:
        macro_state[edgeID] = [[], []]
    return macro_state


def collect_macro_state(traci, step, record_buffer):
    if step < 100:  # TODO: ugly way, to improve startup way
        return
    
    edgeIDs = traci.edge.getIDList()
    for edgeID in edgeIDs:
        record_buffer[edgeID][0].append(traci.edge.getLastStepVehicleNumber(edgeID))
        record_buffer[edgeID][1].append(traci.edge.getTraveltime(edgeID))  # TODO: need check this equation