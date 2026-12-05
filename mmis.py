import os
import argparse
from pathlib import Path
import shutil
from time import perf_counter
import traci
from micro.runlog import ROOT, progress, run_logged, standalone_input, standalone_paths
from micro.utils import collect_vehicles_number, color_set, mmis_vehrou_generate, \
    reset_route_remains, concat_summary, generate_route, generate_eval_info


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
    parser.add_argument('--rou-temp', type=str, default="T.es3.rou.xml", help='Vehicle template under data/sumo')
    parser.add_argument('--input-prefix', type=str, default="suzhou", help='Simulation network name')
    
    parser.add_argument('--macro', type=str, default="iGP-MMI", help='Select macro method')

    parser.add_argument('--network', type=str, default="suzhou", help='Simulation network')
    parser.add_argument('--base', type=str, default="link-based", help='Demand data flow mode')

    parser.add_argument('--eval', action='store_true', help='Evaluation, it will be very slow when eval')
    
    parser.add_argument('--sample', action='store_true', help='Sample while simulation')
    parser.add_argument('--freq', type=int, default=15, help='Frequency for sampling in second')

    args = parser.parse_args()
    return args


if __name__ == '__main__':
    args = parser_args()
    os.chdir(ROOT)
    started = perf_counter()
    record, work, shared = standalone_paths(args, Path("MMIS") / args.macro.split("-")[-1])

    if args.sample:
        (work / "samples" / f"freq{args.freq}").mkdir(parents=True)
    inputs, num_demands = standalone_input(args, work, shared)
    shutil.copyfile(inputs / f"{args.network}_od_1.csv", work / f"{args.network}_od_1.csv")
    solver = work / "s4ma.exe"
    run_logged(["g++", f"macro/iGP/{args.macro}.cpp", "-o", solver, "-std=c++11"], work / "build.log")

    for idx in range(1, args.period + 1):

        progress.info("MMIS period %d/%d", idx, args.period)
        run_logged([solver, str(idx), work, args.network, args.base], work / f"solver_{idx}.log")

        mmis_vehrou_generate(xml_file="data/sumo/" + args.rou_temp, 
                             od_file=work / f"{args.network}_od_{idx}.csv",
                             path_file=work / f"paths_{idx}.txt",
                             out_file=work / f"{args.network}.rou.xml",
                             vehicles=num_demands // args.period,
                             period=idx)
        shutil.copyfile(work / f"{args.network}.rou.xml", work / f"{args.network}.rou_{idx}.xml")

        sumo_config = ["sumo", "-n", f"data/sumo/{args.network}/{args.network}.net.xml", "-r", f"{work}/{args.network}.rou.xml",
                       "--begin", str(900 * (idx - 1)), "--summary-output", f"{work}/summary_{idx}.xml",
                       "--error-log", f"{work}/sumo_{idx}.log", "--no-step-log", "--time-to-teleport", "0"]

        if args.sample:
            generate_eval_info(args.network, work, args.freq, idx)
            sumo_config += ["-a", f"{work}/{args.network}.info.xml"]

        if idx > 1:
            sumo_config += ["--load-state", f"{work}/state_{idx - 1}.xml"]

        traci.start(sumo_config)

        if idx > 1:
            reset_route_remains(traci, work / f"{args.network}.rou.xml", color_set[idx - 1])

        for step in range(900):
            traci.simulationStep()

        if idx < args.period:
            collect_vehicles_number(traci, args.network, idx, record, work, args.base, input_dir=inputs)
        
        traci.simulation.saveState(str(work / f"state_{idx}.xml"))

        traci.close()

    concat_summary(args.period, str(work))
    generate_route(args.network, args.period, str(work))
    shutil.copyfile(work / "summary.xml", record / f"summary-{args.mode}-{work.name}.xml")
    shutil.copyfile(work / f"{args.network}.rou.xml", record / f"{args.network}.rou-{args.mode}-{work.name}.xml")
    (work / "times.txt").write_text(f"{perf_counter() - started}\n")
    progress.info("Finished %d periods. Outputs: %s", args.period, work)
