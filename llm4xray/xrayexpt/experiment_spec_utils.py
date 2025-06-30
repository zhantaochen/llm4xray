import numpy as np
from scipy.optimize import curve_fit
import matplotlib.pyplot as plt

def gaussian(x, a, x0, sigma, offset=0):
    """Gaussian function with amplitude, center, width, and offset parameters."""
    return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset

def lorentzian(x, a, x0, gamma, offset=0):
    """Lorentzian function with amplitude, center, width, and offset parameters."""
    return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset

def tophat(x, A, x0, sigma, d, offset=0):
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

class FitUtils:
    def __init__(self, min_snr=2.0):
        """
        Initialize the fitting utilities.
        
        Args:
            min_snr (float): Minimum signal-to-noise ratio for valid peak detection
        """
        self.min_snr = min_snr
        
    def fit_curve(self, x, y, curve_type='gaussian'):
        """
        Fit a curve to the given data.
        
        Args:
            x (array-like): x-axis data
            y (array-like): y-axis data
            curve_type (str): Type of curve to fit ('gaussian' or 'lorentzian')
            
        Returns:
            dict: Fitted parameters and quality metrics
        """
        # Convert inputs to numpy arrays
        x = np.array(x)
        y = np.array(y)
        
        # Get noise level estimate from the lowest 10% of data points
        sorted_y = np.sort(y)
        noise_level = np.mean(sorted_y[:max(1, int(len(sorted_y) * 0.1))])
        noise_std = np.std(sorted_y[:max(1, int(len(sorted_y) * 0.1))])
        
        # Get signal level from peak
        signal_level = np.max(y) - noise_level
        
        # Calculate SNR
        snr = signal_level / (noise_std if noise_std > 0 else 1e-10)
        
        # Check if SNR is too low
        if snr < self.min_snr:
            raise ValueError(f"Signal-to-noise ratio too low: {snr:.2f} < {self.min_snr}")
        
        # Subtract baseline for better fitting
        y_corrected = y - noise_level
        
        # Set initial parameters more carefully
        max_idx = np.argmax(y_corrected)
        max_val = y_corrected[max_idx]
        peak_x = x[max_idx]
        
        # Get width estimate by finding half-maximum points
        half_max_val = max_val / 2
        above_half_max = y_corrected > half_max_val
        if np.sum(above_half_max) > 1:
            # Find indices where signal crosses half-maximum
            indices = np.where(above_half_max)[0]
            width_est = x[indices[-1]] - x[indices[0]]
            # Ensure width is positive and reasonable
            width_est = max(width_est, (max(x) - min(x)) / 20)
        else:
            # Default width if we can't estimate
            width_est = (max(x) - min(x)) / 10
        
        try:
            if curve_type == 'gaussian':
                popt, pcov = curve_fit(
                    gaussian, x, y, 
                    p0=[max_val, peak_x, width_est/2.355, noise_level],  # 2.355 converts FWHM to sigma
                    bounds=([0, min(x), 0, 0], [np.inf, max(x), (max(x)-min(x)), np.inf])
                )
            elif curve_type == 'lorentzian':
                popt, pcov = curve_fit(
                    lorentzian, x, y, 
                    p0=[max_val, peak_x, width_est/2, noise_level],  # Width parameter is half-width at half-maximum
                    bounds=([0, min(x), 0, 0], [np.inf, max(x), (max(x)-min(x)), np.inf])
                )
            elif curve_type == 'tophat':
                # Initial guess: [A, x0, sigma, d, offset]
                p0 = [
                    y.max(),  # A: amplitude
                    peak_x,       # x0: center position
                    (x.max()-x.min()) * 0.1,  # sigma: width parameter
                    (x.max()-x.min()) * 0.2,  # d: half-width of top-hat
                    y.min()           # offset: baseline
                ]
                
                # Parameter bounds (optional, can help with convergence)
                bounds = (
                    [0, np.min(x), 0, 0, -np.inf],           # Lower bounds
                    [np.inf, np.max(x), np.inf, (x.max()-x.min()), np.inf]  # Upper bounds
                )
                
                popt, pcov = curve_fit(tophat, x, y, 
                                    p0=p0, bounds=bounds)
            else:
                raise ValueError("curve_type must be 'gaussian' or 'lorentzian'")
            
            # Calculate fit quality
            perr = np.sqrt(np.diag(pcov))
            relative_errors = np.abs(perr / popt)
            
            # Check for suspicious fit parameters
            if relative_errors[1] > 0.5:  # Center position error > 50%
                raise ValueError(f"Center position uncertainty too high: {relative_errors[1]:.2f}")
            
            if curve_type == 'gaussian':
                result = {
                    'a': float(popt[0]),
                    'x0': float(popt[1]),
                    'sigma': float(popt[2]),
                    'offset': float(popt[3]),
                    'snr': float(snr),
                    'rel_errors': [float(re) for re in relative_errors]
                }
            elif curve_type == 'lorentzian':
                result = {
                    'a': float(popt[0]),
                    'x0': float(popt[1]),
                    'gamma': float(popt[2]),
                    'offset': float(popt[3]),
                    'snr': float(snr),
                    'rel_errors': [float(re) for re in relative_errors]
                }
            elif curve_type == 'tophat':
                result = {
                    'a': float(popt[0]),
                    'x0': float(popt[1]),
                    'sigma': float(popt[2]),
                    'd': float(popt[3]),
                    'offset': float(popt[4]),
                    'snr': float(snr),
                    'rel_errors': [float(re) for re in relative_errors]
                }
            
            return result
            
        except Exception as e:
            raise e