import os
import argparse
from tqdm import tqdm

import traci
import sumolib

import pandas as pd

from macro.OD import generate_taz_input, generate_input
from micro.utils import collect_vehicles_number, color_set, mmis_vehrou_generate, \
    reset_route_remains, concat_summary, generate_route, generate_eval_info, concat_sample_mmis  # init_macro_state, collect_macro_state, save_macro_state


def parser_args():
    parser = argparse.ArgumentParser()

    parser.add_argument('period', type=int, help='Period numbers')
    parser.add_argument('pairs', type=int, help='Number of OD pairs')
    parser.add_argument('num', type=float, help='Number of demand for each pair')
    parser.add_argument('method', type=str, help='OD generate method')

    parser.add_argument('--work-dir', type=str, default=None, help='The path of output') 
    parser.add_argument('--input-dir', type=str, default=None, help='The path of demand input')
    parser.add_argument('--record-dir', type=str, default=None, help='The path of key record')

    parser.add_argument('--mode', type=str, default="mmis", help='Simulation mode') 
    parser.add_argument('--rou-temp', type=str, default="T.rou.xml", help='Template of rou file')
    parser.add_argument('--input-prefix', type=str, default="suzhou", help='Simulation network name')
    
    parser.add_argument('--macro', type=str, default="iGP-MMI", help='Select macro method')
    parser.add_argument('--calib', type=str, default=None, help='5/15/30/100')

    parser.add_argument('--network', type=str, default="suzhou", help='Simulation network')
    parser.add_argument('--base', type=str, default="link-based", help='Demand data flow mode')

    parser.add_argument('--eval', action='store_true', help='Evaluation, it will be very slow when eval')
    
    parser.add_argument('--sample', action='store_true', help='Sample while simulation')
    parser.add_argument('--freq', type=int, default=15, help='Frequency for sampling in second')

    args = parser.parse_args()
    return args


if __name__ == '__main__':
    args = parser_args()

    if args.record_dir is None:
        pairs = f"-{args.pairs}pairs-{int(args.num)}x" if args.method == "rule" else f"-{round(args.num, 2)}x"
        args.record_dir = f"log/{args.network}/{args.method}-{args.period}period{pairs}"

    if args.work_dir is None:
        args.work_dir = args.record_dir + f"/MMIS/{args.macro.split('-')[-1]}"
    if args.calib is not None:
        args.work_dir = args.work_dir + f"-calib{args.calib}"
    
    if args.input_dir is None:
        args.input_dir = args.record_dir + "/input"

    os.system(f"mkdir -p {args.record_dir}")
    os.system(f"mkdir -p {args.work_dir}")
    os.system(f"mkdir -p {args.input_dir}")

    if args.sample:
        os.system(f"mkdir -p {args.work_dir}/samples/freq{args.freq}")

    num_demands = generate_input(args.method, args.period, args.pairs, args.num, args.input_dir, args.network, args.base)

    os.system(f"cp {args.input_dir}/{args.network}_od_1.csv {args.work_dir}/{args.network}_od_1.csv")
    os.system(f"g++ macro/iGP/{args.macro}.cpp -o {args.work_dir}/s4ma.exe -std=c++11")

    for idx in range(1, args.period + 1):

        print(f"############################################ Period {idx} ############################################")

        os.system(f"{args.work_dir}/s4ma.exe {idx} {args.work_dir} {args.calib} {args.network} {args.base}")

        mmis_vehrou_generate(xml_file="data/sumo/" + args.rou_temp, 
                             od_file=args.work_dir + f"/{args.network}_od_{idx}.csv", 
                             path_file=args.work_dir + f"/paths_{idx}.txt", 
                             out_file=args.work_dir + f"/{args.network}.rou.xml", 
                             vehicles=num_demands // args.period,
                             period=idx)
        os.system(f"cp {args.work_dir}/{args.network}.rou.xml {args.work_dir}/{args.network}.rou_{idx}.xml")

        sumo_config = ["sumo", "-n", f"data/sumo/{args.network}/{args.network}.net.xml", "-r", f"{args.work_dir}/{args.network}.rou.xml", 
                       "--begin", f"{900 * (idx - 1)}", "--summary-output", f"{args.work_dir}/summary_{idx}.xml"]
        sumo_config += ["--time-to-teleport", "0"]

        if args.sample:
            generate_eval_info(args.network, args.work_dir, args.freq, idx)
            sumo_config += ["-a", f"{args.work_dir}/{args.network}.info.xml"]

        if idx > 1:
            sumo_config += ["--load-state", f"{args.work_dir}/state_{idx - 1}.xml"]

        traci.start(sumo_config)

        if idx > 1:
            reset_route_remains(traci, f"{args.work_dir}/{args.network}.rou.xml", color_set[idx - 1])

        for step in range(900):
            traci.simulationStep()

        if idx < args.period:
            collect_vehicles_number(traci, args.network, idx, args.record_dir, args.work_dir, args.base)
        
        traci.simulation.saveState(f"{args.work_dir}/state_{idx}.xml")

        traci.close()

    concat_summary(args.period, args.work_dir)
    generate_route(args.network, args.period, args.work_dir)

    os.system(f"cp {args.work_dir}/summary.xml {args.record_dir}/summary-{args.mode}-{args.work_dir.split('/')[-1]}.xml")
    os.system(f"cp {args.work_dir}/{args.network}.rou.xml {args.record_dir}/{args.network}.rou-{args.mode}-{args.work_dir.split('/')[-1]}.xml")