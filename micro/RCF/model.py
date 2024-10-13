__all__ = ["BPR_density_loss", "BPR_density",
           "BPR_flow_loss", "BPR_flow"]

def BPR_density_loss(density, travel_time, params):
    t0, kj, alpha, beta = params
    travel_time_pred = t0 * (1 + alpha * (density / kj) ** beta)
    return ((travel_time - travel_time_pred) ** 2).mean()


def BPR_flow_loss(flow, travel_time, params):
    t0, C, alpha, beta = params
    travel_time_pred = t0 * (1 + alpha * (flow / C) ** beta)
    return (travel_time - travel_time_pred) ** 2


def BPR_density(density, params):
    t0, kj, alpha, beta = params
    travel_time_pred = t0 * (1 + alpha * (density / kj) ** beta)
    return travel_time_pred


def BPR_flow(flow, travel_time, params):
    t0, C, alpha, beta = params
    travel_time_pred = t0 * (1 + alpha * (flow / C) ** beta)
    return travel_time_pred