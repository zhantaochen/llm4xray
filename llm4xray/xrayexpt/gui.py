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
# from .experiment import XrayExperiment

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
    
    # Button to trigger simulation update
    update_button = param.Action(lambda x: x.param.trigger('update_button'), doc="Run Simulation")
    
    def __init__(self, **params):
        super().__init__(**params)
        beam_params = {
            'wavelength': 1.6083041412808354
        }
        self.experiment = XrayExperiment(beam_params=beam_params)
        
        # Initialize all the plots
        self.layout =  pn.GridSpec(
            height=1000,             # Set overall height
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
            height=400,             # Fixed height for the plotly component
            # sizing_mode='stretch_width'
        )

        self.layout[1, 0] = pn.pane.Matplotlib(
            self.mpl_q_vectors_x,
            height=400,             # Fixed height for the plotly component
            sizing_mode='stretch_width')
        self.layout[1, 1] = pn.pane.Matplotlib(
            self.mpl_q_vectors_y,
            height=400,             # Fixed height for the plotly component
            sizing_mode='stretch_width')
        self.layout[1, 2] = pn.pane.Matplotlib(
            self.mpl_q_vectors_z,
            height=400,             # Fixed height for the plotly component
            sizing_mode='stretch_width')


        # Add the rightmost plot and parameter controls
        self.layout[0, 3:5] = pn.pane.Matplotlib(
            self.mpl_diff_pattern,
            height=500,             # Fixed height for the plotly component
            sizing_mode='stretch_width'
        )
    
    def create_parameter_controls(self):
        # Create a list to hold all parameter rows
        param_rows = []
        
        # Define the parameters and their initial step sizes
        parameters = [
            ('distance', 'Distance', 10.0),
            ('delta', 'Delta', 0.1),
            ('nu', 'Nu', 0.1),
            ('phi', 'Phi', 0.1),
            ('chi', 'Chi', 0.1),
            ('eta', 'Eta', 0.1),
            ('mu', 'Mu', 0.1),
            ('dt', 'Dt', 1.0),
        ]
        
        # Create a control row for each parameter
        for param_name, label, default_step in parameters:
            # Get current value from the parameter
            current_value = getattr(self, param_name)
            
            # Create a row for this parameter
            param_row = pn.Row()
            
            # Create input widget with current value
            input_widget = pn.widgets.FloatInput(
                name=label,
                value=current_value,
                step=default_step
            )
            
            # Create step size input widget
            step_widget = pn.widgets.FloatInput(
                name=f"Δ {label}",
                value=default_step,
                step=default_step/10,  # Step for the step input is 1/10 of default
                width=100  # Make it smaller than the main input
            )
            
            # When step size changes, update the main input's step size
            step_widget.param.watch(
                lambda event, widget=input_widget: setattr(widget, 'step', event.new),
                'value'
            )
            
            # Link the widget to the parameter with rounding
            def update_param(event, pname=param_name):
                # Round to 6 decimal places to avoid floating point issues
                rounded_value = round(event.new, 6)
                setattr(self, pname, rounded_value)
            
            input_widget.param.watch(update_param, 'value')
            
            # When parameter changes, update widget
            def update_widget(event, widget=input_widget):
                # Round to 6 decimal places to avoid floating point issues
                rounded_value = round(event.new, 6)
                setattr(widget, 'value', rounded_value)
            
            self.param.watch(update_widget, param_name)
            
            # Add widgets to the row
            param_row.append(input_widget)
            param_row.append(step_widget)
            param_rows.append(param_row)
        
        # Stack all parameter rows into a column
        return pn.Column(*param_rows, margin=(5, 2))
    
    # def view(self):
    #     """Create the Panel layout for the GUI"""
    #     # Create parameter widgets table (without the update button)
    #     param_widgets = pn.Param(
    #         self.param, 
    #         parameters=['distance', 'delta', 'nu', 'phi', 'chi', 'eta', 'mu', 'dt'],  # Explicitly list parameters to include
    #         widgets={
    #             'distance': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'delta': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'nu': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'phi': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'chi': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'eta': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'mu': {'width': 100, 'sizing_mode': 'stretch_width'},
    #             'dt': {'width': 100, 'sizing_mode': 'stretch_width'},
    #         },
    #         show_name=True,
    #         name='Parameters',
    #         sizing_mode='stretch_width'
    #     )
        
    #     # Create a separate update button
    #     update_button = pn.widgets.Button(
    #         name="Run Simulation",
    #         button_type="primary",
    #         width=50,
    #         height=50
    #     )
    #     update_button.on_click(lambda event: self.param.trigger('update_button'))
        
    #     # Add the main plotly figure (top left, spanning multiple rows and columns)
    #     self.layout[0, 0:3] = pn.pane.Plotly(
    #         self.plotly_fig, 
    #         height=400, 
    #         # sizing_mode='stretch_width'
    #     )

    #     self.layout[1, 0] = pn.pane.Matplotlib(
    #         self.mpl_q_vectors_x,
    #         height=400,
    #         sizing_mode='stretch_width')
    #     self.layout[1, 1] = pn.pane.Matplotlib(
    #         self.mpl_q_vectors_y,
    #         height=400,
    #         sizing_mode='stretch_width')
    #     self.layout[1, 2] = pn.pane.Matplotlib(
    #         self.mpl_q_vectors_z,
    #         height=400,
    #         sizing_mode='stretch_width')

    #     # Add the parameter controls to the right side
    #     parameter_controls = self.create_parameter_controls()
        
    #     # Place the detector image at the top right
    #     self.layout[0, 3:5] = pn.pane.Matplotlib(
    #         self.mpl_diff_pattern,
    #         height=500,
    #         sizing_mode='stretch_width'
    #     )
        
    #     # Place parameter widgets
    #     self.layout[1, 3] = param_widgets
    #     self.layout[1, 4] = parameter_controls
        
    #     # Place the update button in a separate position
    #     # Option 1: Place it at the bottom of a column
    #     # self.layout[2, 3] = update_button
        
    #     # Option 2: Center it in a row with some spacing
    #     self.layout[2, 1] = pn.Row(pn.Spacer(), update_button, pn.Spacer(), sizing_mode='stretch_width')
        
    #     # Option 3: Place it in the header of a panel
    #     # header_panel = pn.panel(update_button, header="Controls", sizing_mode='stretch_width')
    #     # self.layout[2, 3:5] = header_panel
        
    #     return self.layout
    
    def view(self):
        """Create the Panel layout for the GUI"""
        # Create parameter widgets table
        param_widgets = pn.Param(
            self.param, 
            widgets={
                'distance': {'width': 100, 'sizing_mode': 'stretch_width'},
                'delta': {'width': 100, 'sizing_mode': 'stretch_width'},
                'nu': {'width': 100, 'sizing_mode': 'stretch_width'},
                'phi': {'width': 100, 'sizing_mode': 'stretch_width'},
                'chi': {'width': 100, 'sizing_mode': 'stretch_width'},
                'eta': {'width': 100, 'sizing_mode': 'stretch_width'},
                'mu': {'width': 100, 'sizing_mode': 'stretch_width'},
                'dt': {'width': 100, 'sizing_mode': 'stretch_width'},
            },
            show_name=True,
            name='Parameters',
            sizing_mode='stretch_width'
        )
        
        
        # Add the main plotly figure (top left, spanning multiple rows and columns)
        self.layout[0, 0:3] = pn.pane.Plotly(
            self.plotly_fig, 
            height=400, 
            # sizing_mode='stretch_width'
        )

        self.layout[1, 0] = pn.pane.Matplotlib(
            self.mpl_q_vectors_x,
            height=400,
            sizing_mode='stretch_width')
        self.layout[1, 1] = pn.pane.Matplotlib(
            self.mpl_q_vectors_y,
            height=400,
            sizing_mode='stretch_width')
        self.layout[1, 2] = pn.pane.Matplotlib(
            self.mpl_q_vectors_z,
            height=400,
            sizing_mode='stretch_width')


        # Add the rightmost plot and parameter controls
        self.layout[1, 3] = param_widgets
        self.layout[0, 3:5] = pn.pane.Matplotlib(
            self.mpl_diff_pattern,
            height=400,             # Fixed height for the plotly component
            sizing_mode='stretch_width'
        )

        # Add the parameter controls to the right side
        parameter_controls = self.create_parameter_controls()
        self.layout[1, 4] = parameter_controls
        
        # # Add update button at the bottom of controls
        # update_button = pn.widgets.Button(
        #     name="Update Simulation",
        #     button_type="primary",
        #     width=150
        # )
        # update_button.on_click(lambda event: self.update_plots())
        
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