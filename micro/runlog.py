import json
import logging
import os
from itertools import count
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "log"
progress = logging.getLogger("mmis")


def log_path(path):
    path = (ROOT / path).resolve()
    if LOG not in path.parents:
        raise ValueError(f"Choose an output directory under {LOG}: {path}")
    return path


def new_run(path, subdirectory=""):
    path = log_path(path)
    for number in count(1):
        directory = path if number == 1 else path.with_name(f"{path.name}-{number}")
        try:
            (directory / subdirectory).mkdir(parents=True)
            return directory
        except FileExistsError:
            continue


def start_log(directory):
    progress.setLevel(logging.INFO)
    progress.propagate = False
    progress.addHandler(logging.StreamHandler(sys.stdout))
    progress.addHandler(logging.FileHandler(directory / "progress.log"))
    progress.info("Log directory: %s", directory)


def run_logged(command, path):
    with path.open("w") as output:
        result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT)
    if result.returncode:
        progress.error("Command failed. See %s", path)
        raise RuntimeError(f"{Path(command[0]).name} failed. See {path}")


def standalone_paths(args, method):
    size = f"{args.pairs}pairs-{int(args.num)}x" if args.method == "rule" else f"{round(args.num, 2)}x"
    path = args.record_dir or LOG / args.network / f"{args.method}-{args.period}period-{size}"
    if args.work_dir:
        record = new_run(path)
        work = new_run(args.work_dir)
    else:
        record = new_run(path, method)
        work = record / method
    inputs = log_path(args.input_dir) if args.input_dir else record / "input"
    inputs.mkdir(parents=True, exist_ok=True)
    record.mkdir(parents=True, exist_ok=True)
    link_name = f"{args.network}_link.csv"
    if args.sample and not (record / link_name).exists():
        shutil.copyfile(ROOT / "data/macro" / args.network / link_name, record / link_name)
    settings = dict(network=args.network, demand=args.method, periods=args.period, scale=args.num,
                    base=args.base, input_dir=os.path.relpath(inputs, record), vehicle_template=args.rou_temp)
    (work / "settings.json").write_text(json.dumps(settings, indent=2) + "\n")
    start_log(work)
    return record, work, inputs


def standalone_input(args, work, shared):
    from macro.OD import generate_input

    inputs = work / "input"
    inputs.mkdir(exist_ok=True)
    total = generate_input(args.method, args.period, args.pairs, args.num, inputs, args.network, args.base)
    if inputs != shared:
        with tempfile.TemporaryDirectory(dir=shared) as staging:
            for source in inputs.glob(f"{args.network}_od_*.csv"):
                copy = Path(staging) / source.name
                shutil.copyfile(source, copy)
                copy.replace(shared / source.name)
    return inputs, total
