# MMIS

![Framework](assets/framework.png)

## Requirements

Download a SUMO source release, add the [ES3](https://doi.org/10.1016/j.trc.2025.105494) car-following model under `src/microsim/cfmodels/`, and register it as `ES3` to match the MMIS vehicle template.
With CMake and a C++ compiler, run `cmake -S . -B build` and `cmake --build build --target sumo duarouter -j4` from the SUMO source root, then set `SUMO_HOME` to that source tree. [Build instructions](https://sumo.dlr.de/docs/Installing/Linux_Build.html)

```bash
conda create -n MMIS python=3.8
conda activate MMIS
conda install numpy pandas lxml tqdm matplotlib

export SUMO_HOME=/path/to/sumo
export PATH="$SUMO_HOME/bin:$PATH"
export PYTHONPATH="$SUMO_HOME/tools:$PYTHONPATH"
```

## Quick Start

Run the commands below from the repository root. Replace `town` with your network name.

### Prepare data

Place your SUMO network at `data/sumo/town/town.net.xml`.

#### Generate macro network

```bash
python macro/xml2csv/xml2csv.py --net town
```

#### Generate candidate OD pairs (optional)

If you need to construct a demand matrix, enumerate the candidate pairs and filter them by reachability.

```bash
mkdir -p log/town
python macro/OD/get_full_od.py --network town --base link-based
g++ -O2 -std=c++11 macro/OD/test_net.cpp -o log/town/check-od
log/town/check-od town link-based
```

The verified pairs are in `data/demand/town/link-based/town_od_verified.csv`. The original `macro/OD/generate.py` also supports rule-based demand and SUMO traffic analysis zones.

### Simulation

```bash
python evaluate.py --network town --periods 4 --scale 1.0
```