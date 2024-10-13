import argparse
import numpy as np
import pandas as pd
from tqdm import tqdm
import matplotlib.pyplot as plt
from functools import partial
from geneticalgorithm import geneticalgorithm as ga

from .model import BPR_density, BPR_density_loss

__all__ = ["calibration"]


def calibration(edge, input_file, fig=None, output_dir=None):
    data = pd.read_csv(input_file, header=None)

    x_gt = data[2]
    y_gt = data[1]
    fitness_func = partial(BPR_density_loss, np.array(x_gt), np.array(y_gt))
    
    epoch = 1
    for iter_number in range(epoch):

        algorithm_param = {'max_num_iteration': 500, \
                           'population_size': 500, \
                           'mutation_probability': 0.2, \
                           'elit_ratio': 0.01, \
                           'crossover_probability': 0.3, \
                           'parents_portion': 0.3, \
                           'crossover_type': 'uniform', \
                           'max_iteration_without_improv': 100}

        varbound = np.array([[1., 100.],  # FFT
                             [0., 1000.], # 200 * NumLanes
                             [0., 1.],
                             [1.01, 10.]])
        
        GA = ga(function=fitness_func, dimension=len(varbound), variable_type='real',
                variable_boundaries=varbound, algorithm_parameters=algorithm_param, function_timeout=20)

        GA.run()

    print(f'Estimated parameters: {GA.best_variable}')

    if fig:
        plt.savefig(output_dir + "/calibration_loss_" + edge + ".png")
        plt.close('all')
        plt.figure(1)
        plt.scatter(x=x_gt, y=y_gt)
        density_sample = np.array([i for i in range(0, 200)])
        plt.plot(density_sample, BPR_density(density_sample, params=GA.best_variable))
        plt.title(f"Calibrated BPR-density | Estimated parameters: {[round(p, 2) for p in GA.best_variable]}")
        plt.xlabel('density')
        plt.ylabel('travel time')
        plt.savefig(output_dir + "/calibrated_" + edge + ".png")
        plt.close('all')

    return GA.best_variable, GA.best_function


# if __name__ == '__main__':
    # parser = argparse.ArgumentParser()
    # parser.add_argument('--edge', type=str, default="503535578#9.71", help='edge ID')
    # parser.add_argument('--input', type=str, default="experiments/study1/results/density/sample_selected_503535578#9.71.csv", help='input path')
    # parser.add_argument('--fig', action='store_true', help='figure')
    # parser.add_argument('--output_dir', type=str, default='experiments/study1/results/density', help='output path')
    # args = parser.parse_args()
    
    # if args.output is None and args.fig:
    #     return -1

    # calibration(args)