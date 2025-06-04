
import numpy as np
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

def _gaussian(x, a, x0, sigma, offset=0):
    """Gaussian function for fitting."""
    return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset


def _lorentzian(x, a, x0, gamma, offset=0):
    """Lorentzian function for fitting."""
    return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset


def _fit_curve(x_data, y_data, fit_type):
    """Fit a curve to the data."""
    
    # Initial parameter guesses
    y_max = np.max(y_data)
    y_min = np.min(y_data)
    x_center = x_data[np.argmax(y_data)]
    x_range = np.max(x_data) - np.min(x_data)
    
    if fit_type == 'gaussian':
        # Initial guess: [amplitude, center, sigma, offset]
        p0 = [y_max - y_min, x_center, x_range / 10, y_min]
        
        popt, pcov = curve_fit(_gaussian, x_data, y_data, p0=p0, maxfev=5000)
        
        # Calculate parameter errors
        perr = np.sqrt(np.diag(pcov))
        
        return {
            'a': popt[0],
            'x0': popt[1], 
            'sigma': popt[2],
            'offset': popt[3],
            'a_err': perr[0],
            'x0_err': perr[1],
            'sigma_err': perr[2],
            'offset_err': perr[3],
            'fit_quality': {
                'r_squared': _calculate_r_squared(y_data, _gaussian(x_data, *popt))
            }
        }
        
    elif fit_type == 'lorentzian':
        # Initial guess: [amplitude, center, gamma, offset]
        p0 = [y_max - y_min, x_center, x_range / 20, y_min]
        
        popt, pcov = curve_fit(_lorentzian, x_data, y_data, p0=p0, maxfev=5000)
        
        # Calculate parameter errors
        perr = np.sqrt(np.diag(pcov))
        
        return {
            'a': popt[0],
            'x0': popt[1],
            'gamma': popt[2], 
            'offset': popt[3],
            'a_err': perr[0],
            'x0_err': perr[1],
            'gamma_err': perr[2],
            'offset_err': perr[3],
            'fit_quality': {
                'r_squared': _calculate_r_squared(y_data, _lorentzian(x_data, *popt))
            }
        }
    
    else:
        raise ValueError(f"Unsupported fit type: {fit_type}")


def _calculate_r_squared(y_true, y_pred):
    """Calculate R-squared value for fit quality."""
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
    return 1 - (ss_res / ss_tot)