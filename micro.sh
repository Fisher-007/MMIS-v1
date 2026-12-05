set -euo pipefail

network=$1
work_dir=$(realpath "$2")
duration=$4
python_bin=${5:-python}
net_file=$(realpath "data/sumo/$network/$network.net.xml")
dua_dir="$work_dir/dua"
if [[ -d "$dua_dir" ]]; then
    dua_dir=$(mktemp -d "$work_dir/dua-XXXXXXXX")
else
    mkdir "$dua_dir"
fi

cd "$dua_dir"
"$python_bin" -u "$SUMO_HOME/tools/assign/duaIterate.py" -n "$net_file" \
    -t "$work_dir/$network.trip.xml" -l 50 --convergence-iterations 10 \
    --max-convergence-deviation 1e-4 --end "$duration" --output-lastRoute \
    --time-to-teleport 0 duarouter--seed 7 duarouter--junction-taz 2>&1 | tee progress.log

shopt -s nullglob
routes=( [0-9][0-9][0-9]/"$network".trip_[0-9][0-9][0-9].rou.xml )
if (( ${#routes[@]} == 0 )); then
    echo "DUA produced no selected routes in $dua_dir" >&2
    exit 1
fi
last_route=${routes[-1]}
cp "$last_route" "$work_dir/$network.rou.xml"
echo "Selected DUA routes: $dua_dir/$last_route"
