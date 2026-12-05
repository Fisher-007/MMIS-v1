#include "../iGP/assignment.hpp"

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "Usage: test_net NETWORK link-based|node-based\n";
        return 1;
    }
    try {
        std::string network = argv[1], base = argv[2];
        if (base != "link-based" && base != "node-based")
            throw std::runtime_error("Unknown OD base " + base);
        bool node_based = base == "node-based";
        std::string prefix = "data/demand/" + network + "/" + base + "/" + network;
        mmis::Network net(network, mmis::Model::LIF);
        auto candidates = mmis::open_input(prefix + "_od_all.csv");
        std::ofstream verified(prefix + "_od_verified.csv");
        if (!verified) throw std::runtime_error("Cannot write verified OD table");
        std::string origin, line;
        mmis::Labels labels;
        while (std::getline(candidates, line)) {
            auto row = mmis::fields(line);
            if (node_based && row.at(0) == row.at(1)) continue;
            if (row[0] != origin) {
                origin = row[0];
                labels = net.shortest_paths(origin, node_based);
            }
            int end = net.last_link(labels, row[1], node_based);
            if (end >= 0 && std::isfinite(labels.seconds[end])) verified << line << '\n';
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
