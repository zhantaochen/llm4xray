from scipy.optimize import curve_fit
import numpy as np

def gaussian(x, a, x0, sigma, offset=0):
    return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset

def lorentzian(x, a, x0, gamma, offset=0):
    return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset

def fit_curve_func(x, y, curve_type='gaussian'):
    if curve_type == 'gaussian':
        popt, pcov = curve_fit(gaussian, x, y, p0=[max(y), x[np.argmax(y)], 1, np.min(y)])
    elif curve_type == 'lorentzian':
        popt, pcov = curve_fit(lorentzian, x, y, p0=[max(y), x[np.argmax(y)], 1, np.min(y)])
    else:
        raise ValueError("curve_type must be 'gaussian' or 'lorentzian'")
    if curve_type == 'gaussian':
        return {
            'a': popt[0],
            'x0': popt[1],
            'sigma': popt[2],
            'offset': popt[3],
        }
    elif curve_type == 'lorentzian':
        return {
            'a': popt[0],
            'x0': popt[1],
            'gamma': popt[2],
            'offset': popt[3],
        }