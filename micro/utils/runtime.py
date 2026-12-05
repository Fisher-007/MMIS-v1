import xml.etree.ElementTree as ET

from traci.exceptions import TraCIException


def reset_route_remains(traci, rou_file, curr_color):
    start = traci.simulation.getTime()
    count = 0
    rejected = []
    for vehicle in ET.parse(rou_file).getroot().iter("vehicle"):
        if float(vehicle.attrib["depart"]) < start:
            route = vehicle.find("route").attrib["edges"].split()
            try:
                traci.vehicle.setRoute(vehicle.attrib["id"], route)
                count += 1
            except TraCIException as error:
                rejected.append((vehicle.attrib["id"], str(error)))
    print(f"Updated routes for {count} carried vehicles")
    if rejected:
        vehicle_id, reason = rejected[0]
        print(f"SUMO kept {len(rejected)} existing routes. First vehicle {vehicle_id}: {reason}")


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
