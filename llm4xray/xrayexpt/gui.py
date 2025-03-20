import panel as pn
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

from llm4xray.xrayexpt.experiment import XrayExperiment

# Enable Panel extensions
pn.extension('plotly')

# Panel-based GUI controller class
class DiffractometerGUI(param.Parameterized):
    # Parameters that will appear in the controls table
    distance = param.Number(400.0, bounds=(100, 500), step=10.0, doc="Detector distance (mm)")
    delta = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Delta angle (degrees)")
    nu = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Nu angle (degrees)")
    phi = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Phi angle (degrees)")
    chi = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Chi angle (degrees)")
    eta = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Eta angle (degrees)")
    mu = param.Number(0.0, bounds=(-180, 180), step=0.1, doc="Mu angle (degrees)")
    dt = param.Number(1.0, bounds=(0.01, 60.0), step=0.1, doc="Exposure time (s)")
    
    # ROI parameters
    roi_x_min = param.Integer(0, bounds=(0, 100), step=1, doc="ROI X minimum")
    roi_x_max = param.Integer(100, bounds=(0, 100), step=1, doc="ROI X maximum")
    roi_z_min = param.Integer(0, bounds=(0, 100), step=1, doc="ROI Z minimum")
    roi_z_max = param.Integer(100, bounds=(0, 100), step=1, doc="ROI Z maximum")
    
    # Scan parameters
    scan_param = param.Selector(objects=['delta', 'nu', 'phi', 'chi', 'eta', 'mu', 'distance'], 
                                default='delta', doc="Parameter to scan")
    scan_min = param.Number(0.0, doc="Minimum value for scan")
    scan_max = param.Number(10.0, doc="Maximum value for scan")
    scan_steps = param.Integer(20, bounds=(2, 1000), doc="Number of scan steps")
    
    # Buttons
    update_button = param.Action(lambda x: x.param.trigger('update_button'), doc="Run Simulation")
    run_scan_button = param.Action(lambda x: x.param.trigger('run_scan_button'), doc="Run Scan")
    
    def __init__(self, **params):
        super().__init__(**params)
        beam_params = {
            'wavelength': 1.6083041412808354
        }
        self.experiment = XrayExperiment(beam_params=beam_params)
        
        # Initialize all the plots
        self.layout =  pn.GridSpec(
            height=1400,             # Set overall height
            width =1200,             # Set overall width
            sizing_mode='stretch_width',
        )
        self._init_plots()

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

        # Initial dummy data
        self.update_plots()

    def _update_diffractometer(self):
        """Update the diffractometer with current parameter values"""
        self.experiment.diffractometer.update_diff_status(
            distance=self.distance,
            delta=self.delta,
            nu=self.nu,
            phi=self.phi,
            chi=self.chi,
            eta=self.eta,
            mu=self.mu
        )
    
    @param.depends('update_button', watch=True)
    def update_plots(self):
        """Update all plots with current simulation results"""
        # Update the diffractometer parameters
        self._update_diffractometer()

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
        det_image = self.experiment.get_detector_image(exposure_time=self.dt)
        self.ax_dp.imshow(det_image.apply_effects().image, 
                          cmap='viridis', origin='lower')
        self.ax_dp.set_aspect('equal')
        self.ax_dp.set_title(f'Detector (ph/pix/s={det_image.avg_photons_per_pixel_per_second:.3e})', 
                             fontdict={'fontsize': 20})
        self.ax_dp.set_xlabel('Pixel $z$', fontdict={'fontsize': 20})
        self.ax_dp.set_ylabel('Pixel $x$', fontdict={'fontsize': 20})
        self.mpl_diff_pattern.tight_layout()

        self.mpl_q_vectors_x.canvas.draw_idle()
        self.mpl_q_vectors_y.canvas.draw_idle()
        self.mpl_q_vectors_z.canvas.draw_idle()
        self.mpl_diff_pattern.canvas.draw_idle()

        self.plotly_fig = go.FigureWidget(self.experiment.diffractometer.visualize_detector_position(show=False))

        
        # Add the main plotly figure (top left, spanning multiple rows and columns)
        self.layout[0, 0:3] = pn.pane.Plotly(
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


    
    # def create_parameter_controls(self):
    #     # Create a list to hold all parameter rows
    #     param_rows = []
        
    #     # Define the parameters and their initial step sizes
    #     parameters = [
    #         ('distance', 'Distance', 10.0),
    #         ('delta', 'Delta', 0.1),
    #         ('nu', 'Nu', 0.1),
    #         ('phi', 'Phi', 0.1),
    #         ('chi', 'Chi', 0.1),
    #         ('eta', 'Eta', 0.1),
    #         ('mu', 'Mu', 0.1),
    #         ('dt', 'Dt', 1.0),
    #     ]
        
    #     # Create a control row for each parameter
    #     for param_name, label, default_step in parameters:
    #         # Get current value from the parameter
    #         current_value = getattr(self, param_name)
            
    #         # Create a row for this parameter
    #         param_row = pn.Row()

    #         param_slider_widget = pn.widgets.FloatSlider(
    #             name=label,
    #             value=current_value,
    #             step=default_step,
    #             width=50,
    #             height=45,
    #         )

    #         param_slider_widget.param.watch(
    #             lambda event, widget=param_slider_widget: setattr(widget, param_name, event.new),
    #             'value'
    #         )
            
    #         # Create input widget with current value
    #         input_widget = pn.widgets.FloatInput(
    #             name=label,
    #             value=current_value,
    #             step=default_step,
    #             height=45,
    #         )
            
    #         # Create step size input widget
    #         step_widget = pn.widgets.FloatInput(
    #             name=f"Δ {label}",
    #             value=default_step,
    #             step=default_step/10,  # Step for the step input is 1/10 of default
    #             width=50,  # Make it smaller than the main input
    #             height=45,
    #         )
            
    #         # When step size changes, update the main input's step size
    #         step_widget.param.watch(
    #             lambda event, widget=input_widget: setattr(widget, 'step', event.new),
    #             'value'
    #         )
            
    #         # Link the widget to the parameter with rounding
    #         def update_param(event, pname=param_name):
    #             # Round to 6 decimal places to avoid floating point issues
    #             rounded_value = round(event.new, 6)
    #             setattr(self, pname, rounded_value)
            
    #         input_widget.param.watch(update_param, 'value')
            
    #         # When parameter changes, update widget
    #         def update_widget(event, widget=input_widget):
    #             # Round to 6 decimal places to avoid floating point issues
    #             rounded_value = round(event.new, 6)
    #             setattr(widget, 'value', rounded_value)
            
    #         self.param.watch(update_widget, param_name)
            
    #         # Add widgets to the row
    #         param_row.append(param_slider_widget)
    #         param_row.append(input_widget)
    #         param_row.append(step_widget)
    #         param_rows.append(param_row)
        
    #     # Stack all parameter rows into a column
    #     return pn.Column(*param_rows)

    def create_parameter_controls(self):
        """Create parameter controls with sliders, inputs, and step widgets in rows"""
        param_rows = []
        
        # Define the parameters and their initial step sizes
        parameters = [
            ('distance', 'Distance', 10.0, (100, 500)),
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
            name='Run Simulation',
            button_type='primary',
            width=120,
            height=30,
            margin=(5, 0, 0, 80)  # Add left margin to align with controls
        )
        update_button.on_click(lambda event: self.param.trigger('update_button'))
        
        # Stack all parameter rows and add button
        return pn.Column(
            pn.pane.Markdown("## Diffractometer Controls", margin=(0, 0, 10, 0)),
            *param_rows,
            update_button,
            margin=(5, 5),
            # height=350,
            # max_height=350,
            sizing_mode='scale_both',
            # scroll=True
        )
    
    def create_scan_widgets(self):
        
        scan_widget_row1 = pn.Row(
            pn.widgets.FloatInput(
                name='ROI X Min',
                value=self.roi_x_min,
                step=1,
            ),
            pn.widgets.FloatInput(
                name='ROI X Max',
                value=self.roi_x_max,
                step=1,
            )
        )
        scan_widget_row2 = pn.Row(
            pn.widgets.FloatInput(
                name='ROI Z Min',
                value=self.roi_z_min,
                step=1,
            ),
            pn.widgets.FloatInput(
                name='ROI Z Max',
                value=self.roi_z_max,
                step=1,
            )
        )
        scan_widget_row3 = pn.Row(
            pn.widgets.Select(
                name='Scan Parameter',
                options=['delta', 'nu', 'phi', 'chi', 'eta', 'mu', 'distance'],
                value='delta'
            ),
            pn.widgets.FloatInput(
                name='Scan Steps',
                value=self.scan_steps,
                step=1,
            )
        )
        scan_widget_row4 = pn.Row(
            pn.widgets.FloatInput(
                name='Scan Min',
                value=self.scan_min,
                step=1,
            ),
            pn.widgets.FloatInput(
                name='Scan Max',
                value=self.scan_max,
                step=1,
            ),
        )
        scan_widget_row5 = pn.Row(
            pn.widgets.Button(name='Run Scan', button_type='primary')
        )

        scan_widgets = pn.Column(scan_widget_row1, scan_widget_row2, scan_widget_row3, scan_widget_row4, scan_widget_row5)
        return scan_widgets
    
    def view(self):
        """Create the Panel layout for the GUI"""
        scan_widgets = self.create_scan_widgets()
        
        
        # Add the main plotly figure (top left, spanning multiple rows and columns)
        self.layout[0, 0:3] = pn.pane.Plotly(
            self.plotly_fig, 
            height=500, 
            # sizing_mode='stretch_width'
        )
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

        self.layout[2, 3] = scan_widgets
        
        return self.layout

# Main app function
def create_app():
    # Create the GUI instance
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