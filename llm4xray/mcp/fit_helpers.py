
import numpy as np
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

def _gaussian(x, a, x0, sigma, offset=0):
    """Gaussian function for fitting."""
    return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset


def _lorentzian(x, a, x0, gamma, offset=0):
    """Lorentzian function for fitting."""
    return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset

def _tophat(x, A, x0, sigma, d, offset=0):
    """
    Top-hat convolution function using error functions.
    
    Args:
        x: Input array
        A: Amplitude parameter
        x0: Center position
        sigma: Width parameter (related to Gaussian broadening)
        d: Half-width of the top-hat function
        offset: Vertical offset
    
    Returns:
        Function values at x
    """
    from scipy.special import erf
    
    result = A * (
        -erf((-d + 2 * (x - x0)) / (2 * np.sqrt(2) * sigma)) +
         erf((d + 2 * (x - x0)) / (2 * np.sqrt(2) * sigma))
    ) / (2 * d) + offset
    
    return result

def _tophat(x, A, x0, sigma, d, offset=0):
    """
    Top-hat convolution function using error functions.
    
    Args:
        x: Input array
        A: Amplitude parameter
        x0: Center position
        sigma: Width parameter (related to Gaussian broadening)
        d: Half-width of the top-hat function
        offset: Vertical offset
    
    Returns:
        Function values at x
    """
    from scipy.special import erf
    
    result = A * (
        -erf((-d + 2 * (x - x0)) / (2 * np.sqrt(2) * sigma)) +
         erf((d + 2 * (x - x0)) / (2 * np.sqrt(2) * sigma))
    ) / (2 * d) + offset
    
    return result


def _calculate_r_squared(y_actual, y_predicted):
    """
    Calculate R-squared value for goodness of fit.
    
    Args:
        y_actual: Actual y values
        y_predicted: Predicted y values from the fit
        
    Returns:
        float: R-squared value
    """
    ss_res = np.sum((y_actual - y_predicted) ** 2)
    ss_tot = np.sum((y_actual - np.mean(y_actual)) ** 2)
    return 1 - (ss_res / ss_tot) if ss_tot != 0 else 0


def _fit_curve(x_data, y_data, fit_type):
    """
    Fit a curve to the data based on the specified fit type.
    
    Args:
        x_data: Independent variable data
        y_data: Dependent variable data
        fit_type: Type of fit ('gaussian', 'lorentzian', 'tophat')
    
    Returns:
        dict: Fitted parameters
    """
    from scipy.optimize import curve_fit
    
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
    
    elif fit_type == 'tophat':
        # Initial guess: [A, x0, sigma, d, offset]
        p0 = [
            y_max - y_min,  # A: amplitude
            x_center,       # x0: center position
            x_range * 0.1,  # sigma: width parameter
            x_range * 0.2,  # d: half-width of top-hat
            y_min           # offset: baseline
        ]
        
        # Parameter bounds (optional, can help with convergence)
        bounds = (
            [0, np.min(x_data), 0, 0, -np.inf],           # Lower bounds
            [np.inf, np.max(x_data), np.inf, x_range, np.inf]  # Upper bounds
        )
        
        popt, pcov = curve_fit(_tophat, x_data, y_data, 
                              p0=p0, bounds=bounds, maxfev=5000)
        
        # Calculate parameter errors
        perr = np.sqrt(np.diag(pcov))
        
        return {
            'A': popt[0],
            'x0': popt[1],
            'sigma': popt[2],
            'd': popt[3],
            'offset': popt[4],
            'A_err': perr[0],
            'x0_err': perr[1],
            'sigma_err': perr[2],
            'd_err': perr[3],
            'offset_err': perr[4],
            'fit_quality': {
                'r_squared': _calculate_r_squared(y_data, _tophat(x_data, *popt))
            }
        }
    
    else:
        raise ValueError(f"Unsupported fit type: {fit_type}")