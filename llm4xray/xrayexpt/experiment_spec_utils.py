import numpy as np
from scipy.optimize import curve_fit
import matplotlib.pyplot as plt

def gaussian(x, a, x0, sigma, offset=0):
    """Gaussian function with amplitude, center, width, and offset parameters."""
    return a * np.exp(-(x - x0)**2 / (2 * sigma**2)) + offset

def lorentzian(x, a, x0, gamma, offset=0):
    """Lorentzian function with amplitude, center, width, and offset parameters."""
    return a * gamma**2 / ((x - x0)**2 + gamma**2) + offset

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
            
            return result
            
        except Exception as e:
            raise e
    
    def plot_fit(self, x, y, fit_params=None, curve_type=None, param_name="Parameter", 
                 save_path=None, return_fig=False):
        """
        Plot data with optional curve fitting.
        
        Args:
            x (array-like): x-axis data
            y (array-like): y-axis data
            fit_params (dict, optional): Pre-computed fit parameters
            curve_type (str, optional): Type of curve to fit ('gaussian' or 'lorentzian')
            param_name (str): Name of the parameter being scanned (for axis label)
            save_path (str, optional): Path to save the figure
            return_fig (bool): Whether to return the figure object
            
        Returns:
            dict: Response containing success status and optional figure
        """
        response = {"success": False, "fit_performed": False}
        
        # Create figure for plotting
        fig = plt.figure(figsize=(6.4, 4.8))
        
        # Plot the data points
        plt.scatter(x, y, color='blue', label='Data points')
        
        # Fit curve if requested and not already provided
        if curve_type and not fit_params:
            try:
                fit_params = self.fit_curve(x, y, curve_type=curve_type)
                response["fit_performed"] = True
            except Exception as fit_error:
                fit_message = f"Fit error: {str(fit_error)}"
                plt.text(0.5, 0.95, fit_message, 
                        horizontalalignment='center', transform=plt.gca().transAxes, 
                        color='red', bbox=dict(facecolor='white', alpha=0.8))
        
        # Plot the fit if parameters are available
        fit_quality_message = ""
        if fit_params and (curve_type or any(k in fit_params for k in ['sigma', 'gamma'])):
            x_smooth = np.linspace(min(x), max(x), 500)
            
            # Determine curve type from fit parameters if not specified
            if not curve_type:
                curve_type = 'gaussian' if 'sigma' in fit_params else 'lorentzian'
                
            if curve_type == 'gaussian':
                y_fit = gaussian(x_smooth, fit_params['a'], fit_params['x0'], 
                                fit_params['sigma'], fit_params['offset'])
                fit_quality_message = f"SNR: {fit_params['snr']:.2f}, Center error: {fit_params['rel_errors'][1]:.2%}"
                plt.plot(x_smooth, y_fit, 'r-', label=f'Gaussian fit (center={fit_params["x0"]:.4f})')
            else:  # lorentzian
                y_fit = lorentzian(x_smooth, fit_params['a'], fit_params['x0'], 
                                  fit_params['gamma'], fit_params['offset'])
                fit_quality_message = f"SNR: {fit_params['snr']:.2f}, Center error: {fit_params['rel_errors'][1]:.2%}"
                plt.plot(x_smooth, y_fit, 'r-', label=f'Lorentzian fit (center={fit_params["x0"]:.4f})')
            
            # Add peak position indicator
            plt.axvline(x=fit_params['x0'], color='green', linestyle='--', alpha=0.7)
            
            # Add fit quality info
            plt.text(0.02, 0.95, fit_quality_message, 
                    horizontalalignment='left', transform=plt.gca().transAxes, 
                    color='darkgreen', bbox=dict(facecolor='white', alpha=0.8))
            
            response["fit_performed"] = True
            
            # Add fit parameters to response
            response.update({
                "center": float(fit_params['x0']),
                "snr": float(fit_params['snr']),
                "amplitude": float(fit_params['a']),
                "offset": float(fit_params['offset']),
                "width": float(fit_params['sigma'] if 'sigma' in fit_params else fit_params['gamma'])
            })
            
        # Set plot labels and title
        plt.xlabel(param_name)
        plt.ylabel('Intensity')
        plt.title(f'Scan Results: Intensity vs {param_name}')
        plt.grid(True, alpha=0.3)
        plt.legend()
        
        # Save to file if requested
        if save_path:
            try:
                import os
                # Ensure the directory exists
                save_dir = os.path.dirname(save_path)
                if save_dir and not os.path.exists(save_dir):
                    os.makedirs(save_dir)
                    
                # Save the figure
                plt.savefig(save_path, bbox_inches='tight', dpi=150)
                save_message = f"Image saved to: {save_path}"
                response["save_message"] = save_message
            except Exception as save_error:
                save_message = f"Failed to save image: {str(save_error)}"
                response["save_error"] = save_message
        
        response["success"] = True
        
        if return_fig:
            response["figure"] = fig
        else:
            plt.close(fig)
            
        return response