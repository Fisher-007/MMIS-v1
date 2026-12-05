#pragma once

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <deque>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace mmis {

enum class Model { LIF, CIF };
const double infinity = std::numeric_limits<double>::infinity();

inline std::ifstream open_input(const std::string& name) {
    std::ifstream file(name);
    if (!file) throw std::runtime_error("Cannot open " + name);
    return file;
}

inline std::vector<std::string> fields(const std::string& line) {
    std::istringstream row(line);
    std::vector<std::string> result;
    std::string value;
    while (std::getline(row, value, ',')) {
        if (!value.empty() && value.back() == '\r') value.pop_back();
        result.push_back(value);
    }
    return result;
}

struct Link {
    std::string id;
    double free_seconds, capacity, power, length_m, lanes;
    double flow, seconds, derivative;
    std::map<int, double> turns;

    void update_cost() {
        double ratio = flow / capacity;
        double z = std::pow(ratio, power);
        seconds = free_seconds * std::pow(1 + z, 2 / power);
        derivative = 2 * free_seconds / std::pow(capacity, power)
                   * std::pow(1 + z, 2 / power - 1) * std::pow(flow, power - 1);
    }
};

struct Node {
    std::vector<int> incoming, outgoing;
};

struct Labels {
    std::vector<double> seconds;
    std::vector<int> parent;
};

struct Network {
    std::vector<Link> links;
    std::map<std::string, int> link_index;
    std::map<std::string, Node> nodes;

    Network(const std::string& name, Model model, double critical_density)
        : Network(name, model, {{"kc", critical_density}}) {}

    Network(const std::string& name, Model model, double critical_density, double power)
        : Network(name, model, {{"kc", critical_density}, {"m", power}}) {}

    Network(const std::string& name, Model model, const std::map<std::string, double>& parameters = {}) {
        const std::string prefix = "data/macro/" + name + "/" + name;
        std::string line;
        auto node_file = open_input(prefix + "_node.csv");
        while (std::getline(node_file, line)) nodes[fields(line).at(0)];

        auto link_file = open_input(prefix + "_link.csv");
        const auto density = parameters.find("kc");
        const auto power = parameters.find("m");
        while (std::getline(link_file, line)) {
            auto row = fields(line);
            double hourly_capacity = std::stod(row.at(3));
            double length = std::stod(row.at(4));
            double free_time = std::stod(row.at(5));
            double lanes = hourly_capacity / 3600;
            double capacity = (density == parameters.end() ? 0.05 : density->second) * lanes * length;
            if (capacity <= 0 || free_time <= 0)
                throw std::runtime_error("Invalid capacity or travel time for link " + row[0]);
            int index = links.size();
            link_index[row[0]] = index;
            nodes.at(row[1]).outgoing.push_back(index);
            nodes.at(row[2]).incoming.push_back(index);
            links.push_back({row[0], free_time, capacity, power == parameters.end() ? 3.0 : power->second,
                             length, lanes, 0, free_time, 0, {}});
        }
        auto connections = open_input(prefix + "_connection.csv");
        while (std::getline(connections, line)) {
            auto row = fields(line);
            double delay = 0;
            if (model == Model::CIF) {
                if (std::stoi(row.at(2)) == 1) {
                    double red = std::stod(row.at(3));
                    delay = 0.5 * red * red / std::stod(row.at(4));
                } else if (std::stoi(row.at(3)) == 0) {
                    delay = 21;
                }
            }
            links.at(link_index.at(row.at(0))).turns[link_index.at(row.at(1))] = delay;
        }
    }

    Labels shortest_paths(const std::string& origin, bool node_based) const {
        Labels labels{std::vector<double>(links.size(), infinity), std::vector<int>(links.size(), -1)};
        std::deque<int> queue;
        std::vector<bool> queued(links.size()), scanned(links.size());
        auto start = [&](int edge) {
            labels.seconds[edge] = links[edge].seconds;
            queue.push_back(edge);
            queued[edge] = true;
        };
        if (node_based) {
            for (int edge : nodes.at(origin).outgoing) start(edge);
        } else {
            start(link_index.at(origin));
        }
        while (!queue.empty()) {
            int edge = queue.front();
            queue.pop_front();
            queued[edge] = false;
            scanned[edge] = true;
            for (const auto& turn : links[edge].turns) {
                int next = turn.first;
                double seconds = labels.seconds[edge] + turn.second + links[next].seconds;
                if (seconds >= labels.seconds[next]) continue;
                labels.seconds[next] = seconds;
                labels.parent[next] = edge;
                if (!queued[next]) {
                    if (scanned[next]) queue.push_front(next);
                    else queue.push_back(next);
                    queued[next] = true;
                }
            }
        }
        return labels;
    }

    int last_link(const Labels& labels, const std::string& destination, bool node_based) const {
        if (!node_based) return link_index.at(destination);
        int best = -1;
        double seconds = infinity;
        for (int link : nodes.at(destination).incoming) {
            if (labels.seconds[link] < seconds) {
                seconds = labels.seconds[link];
                best = link;
            }
        }
        return best;
    }
};

struct Path {
    std::vector<int> edges;
    double turn_seconds, flow;

    double seconds(const Network& net) const {
        double total = turn_seconds;
        for (int edge : edges) total += net.links[edge].seconds;
        return total;
    }
};

struct Demand {
    std::string destination;
    double count;
    std::vector<Path> paths;
};

struct Origin {
    std::string id;
    std::vector<Demand> demands;
};

inline std::vector<Origin> read_od(const std::string& filename) {
    auto file = open_input(filename);
    std::vector<Origin> origins;
    std::map<std::string, size_t> index;
    std::string line;
    while (std::getline(file, line)) {
        auto row = fields(line);
        double count = std::stod(row.at(2));
        if (count <= 0) continue;
        auto entry = index.emplace(row[0], origins.size());
        if (entry.second) origins.push_back({row[0], {}});
        origins[entry.first->second].demands.push_back({row[1], count, {}});
    }
    return origins;
}

inline int reachable_end(const Network& net, const Labels& labels, const std::string& origin,
                         const std::string& destination, bool node_based) {
    int end = net.last_link(labels, destination, node_based);
    if (end < 0 || !std::isfinite(labels.seconds[end]))
        throw std::runtime_error("No allowed path from " + origin + " to " + destination);
    return end;
}

inline bool adjust_paths(Network& net, Demand& od, bool newly_added) {
    auto& paths = od.paths;
    if (paths.size() < 2) return false;
    std::vector<double> cost;
    double used = 0;
    for (const auto& path : paths) {
        cost.push_back(path.seconds(net));
        used += path.flow * cost.back();
    }
    size_t best = std::min_element(cost.begin(), cost.end()) - cost.begin();
    if (!newly_added && 1 - od.count * cost[best] / used <= 1e-3) return false;

    std::vector<double> next(paths.size());
    next[best] = od.count;
    for (size_t i = 0; i < paths.size(); ++i) {
        if (i == best) continue;
        double slope = 0;
        for (int edge : paths[i].edges) slope += net.links[edge].derivative;
        next[i] = paths[i].flow - 0.3 * (cost[i] - cost[best]) / std::max(slope, 1e-13);
        if (next[i] < 1e-13) next[i] = 0;
        next[best] -= next[i];
    }
    for (size_t i = paths.size(); i-- > 0;) {
        for (int edge : paths[i].edges) {
            auto& link = net.links[edge];
            link.flow += next[i] - paths[i].flow;
            if (std::abs(link.flow) < 1e-8) link.flow = 0;
        }
        paths[i].flow = next[i];
    }
    for (const auto& path : paths) {
        for (int edge : path.edges) net.links[edge].update_cost();
    }
    paths.erase(std::remove_if(paths.begin(), paths.end(), [](const Path& p) { return p.flow == 0; }),
                paths.end());
    return true;
}

inline void update_path_sets(Network& net, std::vector<Origin>& origins, bool node_based, bool initial) {
    for (auto& origin : origins) {
        auto labels = net.shortest_paths(origin.id, node_based);
        for (auto& od : origin.demands) {
            int end = reachable_end(net, labels, origin.id, od.destination, node_based);
            Path candidate{{}, 0, initial ? od.count : 0};
            for (int edge = end; edge != -1; edge = labels.parent[edge])
                candidate.edges.push_back(edge);
            std::reverse(candidate.edges.begin(), candidate.edges.end());
            bool exists = std::any_of(od.paths.begin(), od.paths.end(),
                                      [&](const Path& p) { return p.edges == candidate.edges; });
            if (exists) continue;
            for (size_t i = 1; i < candidate.edges.size(); ++i)
                candidate.turn_seconds += net.links[candidate.edges[i-1]].turns.at(candidate.edges[i]);
            if (initial)
                for (int edge : candidate.edges) net.links[edge].flow += od.count;
            od.paths.push_back(std::move(candidate));
            if (!initial) adjust_paths(net, od, true);
        }
    }
}

inline double relative_gap(const Network& net, const std::vector<Origin>& origins, bool node_based) {
    double shortest = 0, used = 0;
    for (const auto& origin : origins) {
        auto labels = net.shortest_paths(origin.id, node_based);
        for (const auto& od : origin.demands) {
            int end = reachable_end(net, labels, origin.id, od.destination, node_based);
            shortest += od.count * labels.seconds[end];
            for (const auto& path : od.paths) used += path.flow * path.seconds(net);
        }
    }
    return used == 0 ? 0 : (used - shortest) / used;
}

inline double assign(Network& net, std::vector<Origin>& origins, bool node_based) {
    update_path_sets(net, origins, node_based, true);
    for (auto& link : net.links) link.update_cost();
    double gap = relative_gap(net, origins, node_based);
    for (int outer = 0; outer < 20 && std::abs(gap) > 1e-6; ++outer) {
        update_path_sets(net, origins, node_based, false);
        std::vector<Demand*> active;
        for (int inner = 0; inner < 1000; ++inner) {
            if (inner % 100 == 0) {
                active.clear();
                for (auto& origin : origins)
                    for (auto& od : origin.demands)
                        if (adjust_paths(net, od, false)) active.push_back(&od);
            }
            std::vector<Demand*> still_changing;
            for (auto* od : active)
                if (adjust_paths(net, *od, false)) still_changing.push_back(od);
            active.swap(still_changing);
            if (active.empty()) break;
        }
        gap = relative_gap(net, origins, node_based);
        std::cout << "Iteration " << outer + 1 << " UEGap " << gap << '\n';
    }
    return gap;
}

inline std::map<std::string, double> parse_es3_flags(int start, int argc, char** argv) {
    std::map<std::string, double> parameters;
    for (int i = start; i < argc; i += 2) {
        const std::string arg = argv[i];
        if ((arg != "--kc" && arg != "--m") || i + 1 >= argc)
            throw std::runtime_error("Unknown option " + arg);
        double value = std::stod(argv[i + 1]);
        if (value <= 0)
            throw std::runtime_error("ES3 kc and m must be positive");
        parameters[arg.substr(2)] = value;
    }
    return parameters;
}

inline int run(int argc, char** argv) {
    if (argc >= 3 && std::string(argv[1]) == "--es3-parameters") {
        Network net(argv[2], Model::LIF, parse_es3_flags(3, argc, argv));
        std::cout << "edge,sf_m_s,kc_veh_m_lane,m\n" << std::setprecision(16);
        for (const auto& link : net.links)
            std::cout << link.id << ',' << link.length_m / link.free_seconds << ','
                      << link.capacity / (link.length_m * link.lanes) << ',' << link.power << '\n';
        return 0;
    }
    if (argc < 5) {
        std::cerr << "Usage: solver PERIOD WORK_DIR NETWORK link-based|node-based [CIF|LIF] [--kc KC] [--m M]\n";
        return 1;
    }
    std::string period = argv[1], work = argv[2], network = argv[3], base = argv[4];
    const std::string path_file = work + "/paths_" + period + ".txt";
    const std::string link_file = work + "/UE_result_" + period + ".csv";
    try {
        std::string impedance = "CIF";
        int flag_start = 5;
        if (flag_start < argc && std::string(argv[flag_start]).rfind("--", 0) != 0) {
            impedance = argv[flag_start++];
        }
        if (impedance != "CIF" && impedance != "LIF")
            throw std::runtime_error("Unknown impedance " + impedance);
        Model model = impedance == "CIF" ? Model::CIF : Model::LIF;
        if (base != "link-based" && base != "node-based")
            throw std::runtime_error("Unknown OD base " + base);
        Network net(network, model, parse_es3_flags(flag_start, argc, argv));
        auto origins = read_od(work + "/" + network + "_od_" + period + ".csv");
        double gap = assign(net, origins, base == "node-based");
        std::cout << "UEGap: " << std::setprecision(12) << gap << '\n';
        std::ofstream paths(path_file);
        std::ofstream links(link_file);
        if (!paths || !links) throw std::runtime_error("Cannot write results in " + work);
        paths << std::setprecision(16);
        links << std::setprecision(16);
        for (const auto& origin : origins)
            for (const auto& od : origin.demands)
                for (const auto& path : od.paths) {
                    paths << origin.id << ',' << od.destination << ',';
                    for (size_t i = 0; i < path.edges.size(); ++i) {
                        if (i) paths << ' ';
                        paths << net.links[path.edges[i]].id;
                    }
                    paths << ',' << path.flow << '\n';
                }
        for (const auto& link : net.links)
            links << link.id << ',' << link.flow << ',' << link.seconds << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::remove(path_file.c_str());
        std::remove(link_file.c_str());
        std::cerr << "MMIS assignment: " << error.what() << '\n';
        return 1;
    }
}

}
