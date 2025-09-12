import panel as pn
# Enable Panel extensions
pn.extension('plotly')
import param
import numpy as np
import plotly.graph_objects as go
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from dataclasses import dataclass

# At the top of gui.py
import sys
from pathlib import Path

# Get the path to the directory containing llm4xray
root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from llm4xray.xrayexpt.experiment_spec import XrayExperimentSPEC
from llm4xray.xrayexpt.gui_utils import fit_curve_func, gaussian, lorentzian

from omegaconf import OmegaConf
import argparse

# Parse command-line arguments
parser = argparse.ArgumentParser(description="Run the Diffractometer Simulation GUI.")
parser.add_argument(
    "--config", "-c", 
    type=str, 
    required=False, 
    help="Path to the configuration file for the diffractometer simulation."
)
args, unknown = parser.parse_known_args()

# Panel-based GUI controller class
class DiffractometerGUI(param.Parameterized):
    # Parameters that will appear in the controls table
    distance = param.Number(400.0, bounds=(100, 1000), step=10.0, doc="Detector distance (mm)")
    delta = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Delta angle (degrees)")
    nu = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Nu angle (degrees)")
    phi = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Phi angle (degrees)")
    chi = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Chi angle (degrees)")
    eta = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Eta angle (degrees)")
    mu = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Mu angle (degrees)")
    dt = param.Number(1.0, bounds=(0.01, 60.0), step=0.1, doc="Exposure time (s)")

    energy = param.Number(7.709, bounds=(1.0, 100.0), step=0.1, doc="X-ray energy (keV)")
    
    # ROI parameters
    roi_x_min = param.Integer(0, bounds=(0, 100), step=1, doc="ROI X minimum")
    roi_x_max = param.Integer(1, bounds=(0, 100), step=1, doc="ROI X maximum")
    roi_z_min = param.Integer(0, bounds=(0, 100), step=1, doc="ROI Z minimum")
    roi_z_max = param.Integer(1, bounds=(0, 100), step=1, doc="ROI Z maximum")
    
    # Scan parameters
    scan_param = param.Selector(objects=['delta', 'nu', 'phi', 'chi', 'eta', 'mu', 'distance'], 
                                default='delta', doc="Parameter to scan")
    scan_min = param.Number(0.0, doc="Minimum value for scan")
    scan_max = param.Number(10.0, doc="Maximum value for scan")
    scan_steps = param.Integer(20, bounds=(2, 1000), doc="Number of scan steps")
    
    # Buttons
    update_button = param.Action(lambda x: x.param.trigger('update_button'), doc="Take Measurement")
    run_scan_button = param.Action(lambda x: x.param.trigger('run_scan_button'), doc="Run Scan")
    fit_scan_button = param.Action(lambda x: x.param.trigger('fit_scan_button'), doc="Fit Scan")
    fit_scan_type   = param.Selector(objects=['gaussian', 'lorentzian'], default='gaussian', doc="Fit curve type")
    
    def __init__(self, config_path=None, **params):
        super().__init__(**params)
        if config_path is None:
            config_path = 'config/demo_expt_Co3Sn2S2.yaml'
        config = OmegaConf.load(config_path)
        self.experiment = XrayExperimentSPEC(
            beam_params=config.beam,
            diffractometer_params=config.diffractometer,
            sample_params=config.sample
        )
        self._init_params()
        self._init_roi()

        # Initialize all the plots
        self.layout =  pn.GridSpec(
            height=1400,             # Set overall height
            width =1200,             # Set overall width
            sizing_mode='stretch_width',
        )
        self._init_plots()
    
    def _init_params(self):
        self.distance = self.experiment.diffractometer.diff_status.distance
        self.delta = self.experiment.diffractometer.diff_status.delta
        self.nu = self.experiment.diffractometer.diff_status.nu
        self.phi = self.experiment.diffractometer.diff_status.phi
        self.chi = self.experiment.diffractometer.diff_status.chi
        self.eta = self.experiment.diffractometer.diff_status.eta
        self.mu = self.experiment.diffractometer.diff_status.mu

    def _init_roi(self):
        """Update ROI parameter bounds based on detector dimensions"""
        # Get detector dimensions
        npix_x = self.experiment.diffractometer.detector.npix_x
        npix_z = self.experiment.diffractometer.detector.npix_z
        
        # Update the parameter bounds
        self.param.roi_x_min.bounds = (0, npix_x)
        self.param.roi_x_max.bounds = (0, npix_x)
        self.param.roi_z_min.bounds = (0, npix_z)
        self.param.roi_z_max.bounds = (0, npix_z)
        
        # Also update the default values to use the full detector by default
        self.roi_x_min = npix_x // 2 - npix_x // 8
        self.roi_z_min = npix_z // 2 - npix_z // 8
        self.roi_x_max = npix_x // 2 + npix_x // 8
        self.roi_z_max = npix_z // 2 + npix_z // 8
        self._update_experiment()

    def _init_plots(self):
        self.plotly_fig = go.FigureWidget(self.experiment.diffractometer.visualize_detector_position(show=False))

        self.mpl_q_vectors_x = Figure(figsize=(5, 5))
        self.ax1 = self.mpl_q_vectors_x.add_subplot(111)
        self.mpl_q_vectors_y = Figure(figsize=(5, 5))
        self.ax2 = self.mpl_q_vectors_y.add_subplot(111)
        self.mpl_q_vectors_z = Figure(figsize=(5, 5))
        self.ax3 = self.mpl_q_vectors_z.add_subplot(111)

        self.mpl_diff_pattern = Figure(figsize=(5, 5))
        self.ax_dp = self.mpl_diff_pattern.add_subplot(111)
        
        self.scan_fig = go.Figure()
        self.scan_fig.update_layout(
            xaxis_title="Parameter Value",
            yaxis_title="Intensity (a.u.)",
            height=300,
            showlegend=False
        )

        # Initial dummy data
        self.update_plots()

    def _update_experiment(self):
        """Update the diffractometer with current parameter values"""
        self.experiment.beam.energy = self.energy
        self.experiment.diffractometer.wavelength = self.experiment.beam.wavelength
        self.experiment.diffractometer.update_diff_status(
            distance=self.distance,
            delta=self.delta,
            nu=self.nu,
            phi=self.phi,
            chi=self.chi,
            eta=self.eta,
            mu=self.mu
        )
        # self.experiment.rois['center_roi'].roi_x_min = self.roi_x_min
        # self.experiment.rois['center_roi'].roi_x_max = self.roi_x_max
        # self.experiment.rois['center_roi'].roi_z_min = self.roi_z_min
        # self.experiment.rois['center_roi'].roi_z_max = self.roi_z_max

    
    @param.depends('update_button', watch=True)
    def update_plots(self):
        """Update all plots with current simulation results"""
        # Update the diffractometer parameters
        self._update_experiment()

        self.ax1.clear()
        self.ax1.contourf(self.experiment.diffractometer.cur_q_vectors_sample[..., 0], 
                          levels=20, linestyles='solid')
        contour = self.ax1.contour(self.experiment.diffractometer.cur_q_vectors_sample[..., 0], 
                                   levels=20, linestyles='solid', colors='black')
        self.ax1.clabel(contour, inline=True, fontsize=12, colors='black')
        self.ax1.set_aspect('equal')

        self.ax1.set_ylabel(r'Pixel $x$', fontsize=20)
        self.ax1.set_xlabel(r'Pixel $z$', fontsize=20)
        self.ax1.set_title(r'$q_x$', fontsize=20)
        self.mpl_q_vectors_x.tight_layout()

        self.ax2.clear()
        self.ax2.contourf(self.experiment.diffractometer.cur_q_vectors_sample[..., 1], 
                          levels=20, linestyles='solid')
        contour = self.ax2.contour(self.experiment.diffractometer.cur_q_vectors_sample[..., 1], 
                                   levels=20, linestyles='solid', colors='black')
        self.ax2.clabel(contour, inline=True, fontsize=12, colors='black')
        self.ax2.set_aspect('equal')

        self.ax2.set_ylabel(r'Pixel $x$', fontsize=20)
        self.ax2.set_xlabel(r'Pixel $z$', fontsize=20)
        self.ax2.set_title(r'$q_y$', fontsize=20)
        self.mpl_q_vectors_y.tight_layout()

        self.ax3.clear()
        self.ax3.contourf(self.experiment.diffractometer.cur_q_vectors_sample[..., 2], 
                          levels=20, linestyles='solid')
        contour = self.ax3.contour(self.experiment.diffractometer.cur_q_vectors_sample[..., 2], 
                                   levels=20, linestyles='solid', colors='black')
        self.ax3.clabel(contour, inline=True, fontsize=12, colors='black')
        self.ax3.set_aspect('equal')

        self.ax3.set_ylabel(r'Pixel $x$', fontsize=20)
        self.ax3.set_xlabel(r'Pixel $z$', fontsize=20)
        self.ax3.set_title(r'$q_z$', fontsize=20)
        self.mpl_q_vectors_z.tight_layout()
        # Run the simulation to get updated data
        # sim_data = self.diffractometer.simulate()

        self.ax_dp.clear()
        det_image = self.experiment._get_detector_image(exposure_time=self.dt)
        self.ax_dp.imshow(det_image.apply_effects().image, 
                          cmap='viridis', origin='lower')
        self.ax_dp.set_aspect('equal')
        self.ax_dp.set_title(f'Detector (ph/pix/s={det_image.avg_photons_per_pixel_per_second:.3e})', 
                             fontdict={'fontsize': 20})
        self.ax_dp.set_xlabel('Pixel $z$', fontdict={'fontsize': 20})
        self.ax_dp.set_ylabel('Pixel $x$', fontdict={'fontsize': 20})
        self.ax_dp.vlines([self.roi_z_min, self.roi_z_max], self.roi_x_min, self.roi_x_max, colors='r', linestyles='dashed')
        self.ax_dp.hlines([self.roi_x_min, self.roi_x_max], self.roi_z_min, self.roi_z_max, colors='r', linestyles='dashed')
        self.ax_dp.set_xlim([0, det_image.image.shape[1]-1])
        self.ax_dp.set_ylim([0, det_image.image.shape[0]-1])
        self.mpl_diff_pattern.tight_layout()

        self.mpl_q_vectors_x.canvas.draw_idle()
        self.mpl_q_vectors_y.canvas.draw_idle()
        self.mpl_q_vectors_z.canvas.draw_idle()
        self.mpl_diff_pattern.canvas.draw_idle()

        self.plotly_fig = go.FigureWidget(self.experiment.diffractometer.visualize_detector_position(show=False))

        # Add the main plotly figure (top left, spanning multiple rows and columns)
        self.layout[0, 0:2] = pn.pane.Plotly(
            self.plotly_fig, 
            height=500,             # Fixed height for the plotly component
            # sizing_mode='stretch_width'
        )
        # Add the rightmost plot and parameter controls
        self.layout[0, 3] = pn.pane.Matplotlib(
            self.mpl_diff_pattern,
            height=500,             # Fixed height for the plotly component
            sizing_mode='stretch_width'
        )

        self.layout[1, 0] = pn.pane.Matplotlib(
            self.mpl_q_vectors_x,
            height=300,             # Fixed height for the plotly component
            sizing_mode='stretch_width')
        self.layout[1, 1] = pn.pane.Matplotlib(
            self.mpl_q_vectors_y,
            height=300,             # Fixed height for the plotly component
            sizing_mode='stretch_width')
        self.layout[1, 2] = pn.pane.Matplotlib(
            self.mpl_q_vectors_z,
            height=300,             # Fixed height for the plotly component
            sizing_mode='stretch_width')
        
        # Add scan results plot
        self.layout[2, 0:3] = pn.pane.Plotly(
            self.scan_fig,
            height=300,
            sizing_mode='stretch_width'
        )
        
    def get_roi_intensity(self, det_image):
        """Calculate the summed intensity in the selected ROI"""
        # Get the detector image data
        image = det_image.apply_effects().image
        
        # Ensure ROI is within bounds
        x_min = max(0, min(self.roi_x_min, image.shape[0]-1))
        x_max = max(0, min(self.roi_x_max, image.shape[0]-1))
        z_min = max(0, min(self.roi_z_min, image.shape[1]-1))
        z_max = max(0, min(self.roi_z_max, image.shape[1]-1))
        
        # Sum the intensity in the ROI
        roi_sum = np.sum(image[x_min:x_max+1, z_min:z_max+1]) / det_image.ADU_per_photon
        return roi_sum
    
    @param.depends('run_scan_button', watch=True)
    def run_scan(self):
        """Run a parameter scan and plot the results"""
        # Prepare arrays for the scan
        param_values = np.linspace(self.scan_min, self.scan_max, self.scan_steps).astype(np.float32)
        intensities = []
        
        # Store original parameter value
        orig_value = getattr(self, self.scan_param)
        
        # Perform the scan
        for value in param_values:
            print(f"Scanning {self.scan_param} = {value}")

            # Update the parameter
            setattr(self, self.scan_param, value)
            
            # Update the diffractometer
            self._update_experiment()
            
            # Get detector image and calculate ROI intensity
            det_image = self.experiment._get_detector_image(exposure_time=self.dt)
            intensity = self.get_roi_intensity(det_image)
            intensities.append(intensity)
        
        # Restore original parameter value
        setattr(self, self.scan_param, orig_value)
        self._update_experiment()
        
        # Store scan results
        self.scan_values = param_values.tolist()
        self.scan_intensities = intensities
        
        # Update the plot
        self.scan_fig = go.Figure()
        self.scan_fig.add_trace(go.Scatter(
            x=param_values,
            y=intensities,
            mode='lines+markers',
            name='ROI Intensity'
        ))
        
        self.scan_fig.update_layout(
            xaxis_title=f"{self.scan_param} Value",
            yaxis_title="Intensity (a.u.)",
            height=300,
            showlegend=False
        )
        
        # Also update the main plots
        self.update_plots()

        self.latest_scan_values = param_values
        self.latest_scan_intensities = intensities

    @param.depends('fit_scan_button', watch=True)
    def fit_scan(self):
        """Fit the scan results with a Gaussian or Lorentzian curve"""
        # Fit the scan results
        popt = fit_curve_func(self.latest_scan_values, self.latest_scan_intensities, 
                              curve_type=self.fit_scan_type)
        self.fit_params = popt
        # Update the plot with the fitted curve
        fit_values = np.linspace(self.scan_min, self.scan_max, 100)
        if self.fit_scan_type == 'gaussian':
            fit_curve = gaussian(fit_values, **popt)
        elif self.fit_scan_type == 'lorentzian':
            fit_curve = lorentzian(fit_values, **popt)
        
        # Update the plot
        self.scan_fig.add_trace(go.Scatter(
            x=fit_values,
            y=fit_curve,
            mode='lines',
            name='Fit Curve'
        ))
        
        # Update the plot layout
        self.scan_fig.update_layout(
            xaxis_title=f"{self.scan_param} Value",
            yaxis_title="Intensity (a.u.)",
            height=300,
            showlegend=False
        )

    def create_parameter_controls(self):
        """Create parameter controls with sliders, inputs, and step widgets in rows"""
        param_rows = []
        
        # Define the parameters and their initial step sizes
        parameters = [
            ('distance', 'Distance', 10.0, (100, 1000)),
            ('delta', 'Delta', 0.1, (-180, 180)),
            ('nu', 'Nu', 0.1, (-180, 180)),
            ('phi', 'Phi', 0.1, (-180, 180)),
            ('chi', 'Chi', 0.1, (-180, 180)),
            ('eta', 'Eta', 0.1, (-180, 180)),
            ('mu', 'Mu', 0.1, (-180, 180)),
            ('dt', 'Dt', 0.1, (0.01, 60.0)),
        ]
        
        # Create a control row for each parameter
        for param_name, label, default_step, bounds in parameters:
            # Get current value from the parameter
            current_value = getattr(self, param_name)
            
            # Row for this parameter with minimal margins
            param_row = pn.Row(margin=(0, 0, 5, 0), height=35)
            
            # Add label with fixed width
            param_label = pn.pane.Markdown(f"**{label}:**", width=80, align='end', margin=(8, 5, 0, 0))
            
            # Create slider widget
            slider_widget = pn.widgets.FloatSlider(
                name='',  # No label, we use our own
                value=current_value,
                start=bounds[0],
                end=bounds[1],
                step=default_step,
                width=250,
                height=40,
                margin=(0, 5, 0, 0)
            )
            
            # Create input widget
            input_widget = pn.widgets.FloatInput(
                name='',  # No label, we use our own
                value=current_value,
                step=default_step,
                width=150,
                height=40,
                margin=(0, 5, 0, 0)
            )
            
            # Create step size control
            step_widget = pn.widgets.FloatInput(
                name='Δ',
                value=default_step,
                step=default_step/10,
                width=60,
                height=40,
                margin=(0, 0, 0, 0)
            )
            
            # When step size changes, update slider and input step sizes
            def update_steps(event, s_widget=slider_widget, i_widget=input_widget):
                s_widget.step = event.new
                i_widget.step = event.new
                
            step_widget.param.watch(update_steps, 'value')
            
            # Bidirectional binding for slider to parameter
            def slider_to_param(event, pname=param_name):
                setattr(self, pname, round(event.new, 6))
                
            def param_to_slider(event, widget=slider_widget):
                widget.value = round(event.new, 6)
                
            slider_widget.param.watch(slider_to_param, 'value')
            self.param.watch(param_to_slider, param_name)
            
            # Bidirectional binding for input to parameter
            def input_to_param(event, pname=param_name):
                if event.new is not None:  # Avoid None values during typing
                    setattr(self, pname, round(event.new, 6))
                
            def param_to_input(event, widget=input_widget):
                widget.value = round(event.new, 6)
                
            input_widget.param.watch(input_to_param, 'value')
            self.param.watch(param_to_input, param_name)
            
            # Add widgets to the row
            param_row.append(param_label)
            param_row.append(slider_widget)
            param_row.append(input_widget)
            param_row.append(step_widget)
            param_rows.append(param_row)
        
        # Create update button
        update_button = pn.widgets.Button(
            name='Measure',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )
        update_button.on_click(lambda event: self.param.trigger('update_button'))

        # Create a button to copy diffractometer status
        copy_status_button = pn.widgets.Button(
            name='Copy Status',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )

        def copy_status(event):
            """Copy the current diffractometer status to the clipboard."""
            try:
                status = self.experiment.diffractometer.get_current_diffractometer_status()
                print(status)
                
                # Option 1: Use pyperclip if installed
                try:
                    import pyperclip
                    pyperclip.copy(status)
                    pn.state.notifications.success("Diffractometer status copied to clipboard!")
                except ImportError:
                    # Option 2: Create a temporary text input widget to copy from
                    temp_input = pn.widgets.TextInput(value=status, visible=False)
                    # Add it to the layout temporarily
                    current_panel = pn.state.curdoc.roots[0]
                    current_panel.append(temp_input)
                    
                    # Use Panel's built-in copy-to-clipboard functionality on a widget
                    temp_input.copy_to_clipboard()
                    
                    # Remove the temporary widget
                    current_panel.remove(temp_input)
                    
                    pn.state.notifications.success("Diffractometer status copied to clipboard!")
            except Exception as e:
                print(f"Error copying to clipboard: {e}")
                pn.state.notifications.error("Failed to copy status to clipboard")

        copy_status_button.on_click(copy_status)

        button_row = pn.Row(update_button, copy_status_button, margin=(5, 0, 0, 80))
        
        # Stack all parameter rows and add button
        return pn.Column(
            pn.pane.Markdown("## Diffractometer Controls", margin=(0, 0, 10, 0)),
            *param_rows,
            # update_button,
            button_row,
            margin=(5, 5),
            # height=350,
            # max_height=350,
            sizing_mode='scale_both',
            # scroll=True
        )
    
    def create_scan_widgets(self):
        # ROI X Min widget with proper linking
        roi_x_min_input = pn.widgets.IntInput(
            name='ROI X Min',
            value=self.roi_x_min,
            step=1,
        )
        roi_x_min_input.link(self, bidirectional=True, value='roi_x_min')
        
        # ROI X Max widget with proper linking
        roi_x_max_input = pn.widgets.IntInput(
            name='ROI X Max',
            value=self.roi_x_max,
            step=1,
        )
        roi_x_max_input.link(self, bidirectional=True, value='roi_x_max')
        
        # ROI Z Min widget with proper linking
        roi_z_min_input = pn.widgets.IntInput(
            name='ROI Z Min',
            value=self.roi_z_min,
            step=1,
        )
        roi_z_min_input.link(self, bidirectional=True, value='roi_z_min')
        
        # ROI Z Max widget with proper linking
        roi_z_max_input = pn.widgets.IntInput(
            name='ROI Z Max',
            value=self.roi_z_max,
            step=1,
        )
        roi_z_max_input.link(self, bidirectional=True, value='roi_z_max')
        
        # Scan Parameter widget with proper linking
        scan_param_input = pn.widgets.Select(
            name='Scan Parameter',
            options=['delta', 'nu', 'phi', 'chi', 'eta', 'mu', 'distance'],
            value=self.scan_param
        )
        scan_param_input.link(self, bidirectional=True, value='scan_param')
        
        # Scan Steps widget with proper linking
        scan_steps_input = pn.widgets.IntInput(
            name='Scan Steps',
            value=self.scan_steps,
            step=1,
        )
        scan_steps_input.link(self, bidirectional=True, value='scan_steps')
        
        # Scan Min widget with proper linking
        scan_min_input = pn.widgets.FloatInput(
            name='Scan Min',
            value=self.scan_min,
            step=0.1,
        )
        scan_min_input.link(self, bidirectional=True, value='scan_min')
        
        # Scan Max widget with proper linking
        scan_max_input = pn.widgets.FloatInput(
            name='Scan Max',
            value=self.scan_max,
            step=0.1,
        )
        scan_max_input.link(self, bidirectional=True, value='scan_max')
        
        # Create rows as in the original code
        scan_widget_row1 = pn.Row(
            roi_x_min_input,
            roi_x_max_input
        )
        scan_widget_row2 = pn.Row(
            roi_z_min_input,
            roi_z_max_input
        )
        scan_widget_row3 = pn.Row(
            scan_param_input,
            scan_steps_input
        )
        scan_widget_row4 = pn.Row(
            scan_min_input,
            scan_max_input
        )
        
        # Create update button
        run_scan_button = pn.widgets.Button(
            name='Run Scan',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )
        run_scan_button.on_click(lambda event: self.param.trigger('run_scan_button'))

        fit_scan_button = pn.widgets.Button(
            name='Fit Scan',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )
        fit_scan_button.on_click(lambda event: self.param.trigger('fit_scan_button'))

        fit_scan_type_input = pn.widgets.Select(
            name='Fit Type',
            options=['gaussian', 'lorentzian'],
            value='gaussian'
        )
        fit_scan_type_input.link(self, bidirectional=True, value='fit_scan_type')

        set_max_button = pn.widgets.Button(
            name='Set Max',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )

        def set_max_peak(event):
            """Set the scanned parameter to the peak of the fitted curve."""
            try:
                if hasattr(self, 'fit_params'):
                    if self.fit_scan_type == 'gaussian':
                        peak = self.fit_params['x0']
                    elif self.fit_scan_type == 'lorentzian':
                        peak = self.fit_params['x0']
                    setattr(self, self.scan_param, peak)
                    self.param.trigger('update_button')
                else:
                    # If no fit has been performed, fit the scan
                    self.param.trigger('fit_scan_button')
                    set_max_peak(event)
            except Exception as e:
                print(f"An error occurred while setting the max peak: {e}")
            
        set_max_button.on_click(set_max_peak)

        
        # Create a button to copy diffractometer status
        copy_scan_data_button = pn.widgets.Button(
            name='Copy Scan Data',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )

        def copy_scan_data(event):
            """Copy the current diffractometer status to the clipboard."""
            try:
                status = "value,    intensity\n"
                for val, inten in zip(self.latest_scan_values, self.latest_scan_intensities):
                    status += f"{val:10.4f},    {inten:10.4f}\n"
                # Option 1: Use pyperclip if installed
                try:
                    import pyperclip
                    pyperclip.copy(status)
                    pn.state.notifications.success("Diffractometer status copied to clipboard!")
                except ImportError:
                    # Option 2: Create a temporary text input widget to copy from
                    temp_input = pn.widgets.TextInput(value=status, visible=False)
                    # Add it to the layout temporarily
                    current_panel = pn.state.curdoc.roots[0]
                    current_panel.append(temp_input)
                    
                    # Use Panel's built-in copy-to-clipboard functionality on a widget
                    temp_input.copy_to_clipboard()
                    
                    # Remove the temporary widget
                    current_panel.remove(temp_input)
                    
                    pn.state.notifications.success("Diffractometer status copied to clipboard!")
            except Exception as e:
                print(f"Error copying to clipboard: {e}")
                pn.state.notifications.error("Failed to copy status to clipboard")

        copy_scan_data_button.on_click(copy_scan_data)

        scan_widget_row5 = pn.Row(fit_scan_type_input)
        scan_widget_row6 = pn.Row(run_scan_button, fit_scan_button, set_max_button, copy_scan_data_button)
        # Add section headers and create the column layout
        scan_widgets = pn.Column(
            pn.pane.Markdown("## ROI Selection", margin=(0, 0, 5, 0)),
            scan_widget_row1, 
            scan_widget_row2,
            pn.pane.Markdown("## Parameter Scan", margin=(10, 0, 5, 0)), 
            scan_widget_row3, 
            scan_widget_row4, 
            scan_widget_row5,
            scan_widget_row6,
            # height=300,
            # max_height=300,
            sizing_mode='stretch_both',
            # scroll=True
        )
        return scan_widgets
    
    def create_beam_controls(self):
        # Create input widgets for beam energy
        energy_input = pn.widgets.FloatInput(
            name='Energy (keV)',
            value=self.energy,
            step=0.1,
        )
        energy_input.link(self, bidirectional=True, value='energy')
        beam_widgets = pn.Column(
            pn.pane.Markdown("## Beam Controls", margin=(0, 0, 5, 0)),
            energy_input,
            margin=(5, 5),
            sizing_mode='stretch_both',
        )
        return beam_widgets
        
    def view(self):
        """Create the Panel layout for the GUI"""
        scan_widgets = self.create_scan_widgets()
        beam_widgets = self.create_beam_controls()
        
        # Add the main plotly figure (top left, spanning multiple rows and columns)
        self.layout[0, 0:2] = pn.pane.Plotly(
            self.plotly_fig, 
            height=500, 
            # sizing_mode='stretch_width'
        )
        self.layout[0, 2] = beam_widgets

        self.layout[0, 3] = pn.pane.Matplotlib(
            self.mpl_diff_pattern,
            height=500,             # Fixed height for the plotly component
            sizing_mode='stretch_width'
        )

        self.layout[1, 0] = pn.pane.Matplotlib(
            self.mpl_q_vectors_x,
            height=250)
        self.layout[1, 1] = pn.pane.Matplotlib(
            self.mpl_q_vectors_y,
            height=250)
        self.layout[1, 2] = pn.pane.Matplotlib(
            self.mpl_q_vectors_z,
            height=250)

        # Add the parameter controls to the right side
        parameter_controls = self.create_parameter_controls()
        self.layout[1, 3] = parameter_controls

        # Add scan results plot
        self.layout[2, 0:3] = pn.pane.Plotly(
            self.scan_fig,
            height=300,
            sizing_mode='stretch_width'
        )
        self.layout[2, 3] = scan_widgets
        
        return self.layout

# Main app function
def create_app():
    # Create the GUI instance
    if args.config:
        # If a config file is provided, pass it to the GUI
        gui = DiffractometerGUI(config_path=args.config)
    else:
        # Otherwise, create the GUI with default parameters
        gui = DiffractometerGUI()
    
    # Create the Panel app with a title
    app = pn.template.MaterialTemplate(
        title="Diffractometer Simulation GUI",
        sidebar_width=0,  # No sidebar needed
    )
    
    # Add the GUI to the main area
    app.main.append(gui.view())
    
    return app

# Run the app
if __name__ == "__main__":
    app = create_app()
    app.servable()
    pn.serve(app)
    # For inline Jupyter display use: app.show()
    # For a standalone server use: app.servable(); pn.serve(app)