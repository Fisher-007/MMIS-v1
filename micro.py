import os
import argparse
import shutil
import subprocess
import sys
from time import perf_counter
import traci
from micro.runlog import ROOT, progress, standalone_input, standalone_paths
from micro.utils import micro_trip_generate, generate_eval_info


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
    parser.add_argument('--rou-temp', type=str, default="T.es3.rou.xml", help='Vehicle template under data/sumo')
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
    os.chdir(ROOT)
    started = perf_counter()
    record, work, shared = standalone_paths(args, "micro")

    if args.sample:
        (work / "samples" / f"freq{args.freq}").mkdir(parents=True)

    inputs, _ = standalone_input(args, work, shared)

    micro_trip_generate(xml_file="data/sumo/" + args.rou_temp, 
                        csv_file=str(inputs / f"{args.network}_od"),
                        out_file=work / f"{args.network}.trip.xml",
                        period=args.period,
                        base=args.base)

    progress.info("SUMO+DUA assigning routes for %d periods", args.period)
    subprocess.run(["bash", "micro.sh", args.network, work, record, str(900 * args.period), sys.executable], check=True)

    sumo_config = ["sumo", "-n", f"data/sumo/{args.network}/{args.network}.net.xml", "-r", f"{work}/{args.network}.rou.xml",
                   "--begin", "0", "--summary-output", f"{work}/summary.xml", "--error-log", f"{work}/sumo.log",
                   "--no-step-log", "--time-to-teleport", "0"]
    
    if args.sample:
        generate_eval_info(args.network, work, args.freq)
        sumo_config += ["-a", f"{work}/{args.network}.info.xml"]

    traci.start(sumo_config)

    for period in range(1, args.period + 1):
        progress.info("SUMO+DUA replay period %d/%d", period, args.period)
        for step in range(900):
            traci.simulationStep()

    traci.close()

    shutil.copyfile(work / "summary.xml", record / f"summary-{args.mode}.xml")
    shutil.copyfile(work / f"{args.network}.rou.xml", record / f"{args.network}.rou-{args.mode}.xml")
    (work / "times.txt").write_text(f"{perf_counter() - started}\n")
    progress.info("Finished %d periods. Outputs: %s", args.period, work)
