import os
import argparse
from tqdm import tqdm

import traci
import sumolib

import pandas as pd

from macro.OD import generate_taz_input, generate_input
from micro.utils import micro_trip_generate , generate_eval_info  # init_macro_state, collect_macro_state, save_macro_state


def parser_args():
    parser = argparse.ArgumentParser()

    parser.add_argument('period', type=int, help='Period numbers')
    parser.add_argument('pairs', type=int, help='Number of OD pairs')
    parser.add_argument('num', type=float, help='Number of demand for each pair')
    parser.add_argument('method', type=str, help='OD generate method')

    parser.add_argument('--work-dir', type=str, default=None, help='The path of output') 
    parser.add_argument('--input-dir', type=str, default=None, help='The path of demand input')
    parser.add_argument('--record-dir', type=str, default=None, help='The path of key record')

    parser.add_argument('--mode', type=str, default="micro", help='Simulation mode') 
    parser.add_argument('--rou-temp', type=str, default="T.trip.xml", help='Template of rou file')
    parser.add_argument('--input-prefix', type=str, default="suzhou", help='Simulation network name')  # TODO：Deal with different network

    parser.add_argument('--network', type=str, default="suzhou", help='Simulation network')
    parser.add_argument('--base', type=str, default="node-based", help='Demand data flow mode')

    parser.add_argument('--eval', action='store_true', help='Evaluation, it will be very slow when eval')  # TODO: Integrated evaluation
    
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
        args.work_dir = args.record_dir + "/micro"
    
    if args.input_dir is None:
        args.input_dir = args.record_dir + "/input"

    os.system(f"mkdir -p {args.record_dir}")
    os.system(f"mkdir -p {args.work_dir}")
    os.system(f"mkdir -p {args.input_dir}")

    if args.sample:
        os.system(f"mkdir -p {args.work_dir}/samples/freq{args.freq}")

    generate_input(args.method, args.period, args.pairs, args.num, args.input_dir, args.network, args.base)

    micro_trip_generate(xml_file="data/sumo/" + args.rou_temp, 
                        csv_file=args.input_dir + f"/{args.network}_od", 
                        out_file=args.work_dir + f"/{args.network}.trip.xml", 
                        period=args.period,
                        base=args.base)

    os.system(f"bash micro.sh {args.network} {args.work_dir} {args.record_dir} {900 * args.period}")

    sumo_config = ["sumo", "-n", f"data/sumo/{args.network}/{args.network}.net.xml", "-r", f"{args.work_dir}/{args.network}.rou.xml", 
                   "--begin", "0", "--summary-output", f"{args.work_dir}/summary.xml"]
    sumo_config += ["--time-to-teleport", "0"]
    
    if args.sample:
        generate_eval_info(args.network, args.work_dir, args.freq)
        sumo_config += ["-a", f"{args.work_dir}/{args.network}.info.xml"]

    traci.start(sumo_config)

    for step in range(900 * args.period):
        traci.simulationStep()

    traci.close()

    os.system(f"cp {args.work_dir}/summary.xml {args.record_dir}/summary-{args.mode}.xml")
    os.system(f"cp {args.work_dir}/{args.network}.rou.xml {args.record_dir}/{args.network}.rou-{args.mode}.xml")