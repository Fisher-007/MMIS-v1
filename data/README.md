# Network and demand inputs

Use the same name for `<net>` in all three directories (for example, `dublin`). OD means origin–destination.

```text
data/
├── demand/
│   ├── <net>/
│   │   └── link-based/
│   │       ├── taz/
│   │       │   └── <net>_od.csv           # Trips per link pair from traffic analysis zones
│   │       ├── rule/
│   │       │   └── <net>_od.csv           # OD demand generated from rules for selecting links
│   │       ├── periods/
│   │       │   ├── <net>_od_1.csv         # Trips departing in the first 15 minutes
│   │       │   └── ...                    # One numbered file per 15 minutes
│   │       ├── <net>_od_all.csv           # Candidate origin and destination link pairs
│   │       └── <net>_od_verified.csv      # Candidate pairs connected by permitted turns
│   └── ...
├── macro/
│   ├── <net>/
│   │   ├── <net>_connection_full.csv      # All SUMO connections, including junction-internal links
│   │   ├── <net>_connection.csv           # Passenger-car turns with signal timing or priority
│   │   ├── <net>_link.csv                 # Link endpoints, capacity (veh/h), length (m), free-flow time (s)
│   │   └── <net>_node.csv                 # Junction IDs and x/y coordinates
│   └── ...
├── sumo/
│   ├── <net>/
│   │   ├── <net>.net.xml                  # SUMO road network with lanes, turns and signals
│   │   ├── od.taz.xml                     # Optional zones and their entry and exit links
│   │   ├── od.xml                         # Optional trip counts between zones by time interval
│   │   └── od.rou.xml                     # Optional vehicle routes used to build taz/<net>_od.csv
│   ├── ...
│   └── T.es3.rou.xml                      # Shared vehicle type for evaluate.py, mmis.py and micro.py
└── README.md                              # Data layout and Dublin setup
```

The comparison reads the numbered files in `periods/`. Each row is `origin_link,destination_link,vehicle_count`, with no header. The first two columns use SUMO edge IDs. The third counts new departures for that pair during the 15-minute period. 

In the vehicle template `data/sumo/T.es3.rou.xml`. Keep id="type1" because the generated trips and routes use this ID. In a SUMO build with ES3 support, this minimal template selects the ES3 car-following model and leaves other vehicle settings at their defaults.
```xml
<routes>
    <vType id="type1" carFollowModel="ES3"/>
</routes>
```

## Dublin

Download `DCC.net.xml` for the road network and `DCC_emitters.emi.xml` for vehicle departure times and OD pairs. The first file is saved as `dublin.net.xml` so the converter can find it. [Guériau and Dusparic’s Dublin base scenario](https://github.com/maxime-gueriau/ITSC2020_CAV_impact/tree/master/Urban/Simulations/Base)

```bash
mkdir -p data/sumo/dublin
source_url=https://raw.githubusercontent.com/maxime-gueriau/ITSC2020_CAV_impact/master/Urban/Simulations/Base
curl -fL "$source_url/DCC.net.xml" -o data/sumo/dublin/dublin.net.xml
curl -fL "$source_url/DCC_emitters.emi.xml" -o data/sumo/dublin/DCC_emitters.emi.xml
python3 macro/xml2csv/xml2csv.py --net dublin
```
