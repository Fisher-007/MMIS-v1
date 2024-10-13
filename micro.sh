set -e

network=$1
work_dir=$2
record_dir=$3
duration=$4

mkdir -p ${work_dir}/dua
rm -rf ${work_dir}/dua/*

root=$(pwd)
echo ${root}

cd ${work_dir}/dua
python $SUMO_HOME/tools/assign/duaIterate.py -n ${root}/data/sumo/${network}/${network}.net.xml \
                                             -t ../${network}.trip.xml               \
                                             -l 50                               \
                                             --convergence-iterations 10         \
                                             --max-convergence-deviation 1e-4    \
                                             --end $duration                     \
                                             --output-lastRoute                  \
                                             --time-to-teleport 0                \
                                             duarouter--seed 7                   \
                                             duarouter--junction-taz             

cd ${root}

cp ${work_dir}/dua/049/${network}.trip_049.rou.xml ${work_dir}/${network}.rou.xml