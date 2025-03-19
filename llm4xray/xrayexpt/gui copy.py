import panel as pn
import param
import numpy as np
import plotly.graph_objects as go
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from dataclasses import dataclass

# Enable Panel extensions
pn.extension('plotly')

# Your dataclass for diffractometer status
@dataclass
class DiffractometerStatus:
    distance: float = 400.0
    delta: float = 0.0
    nu: float = 0.0
    phi: float = 0.0
    chi: float = 0.0
    eta: float = 0.0
    mu: float = 0.0

# Your diffractometer class (simplified for this template)
class Diffractometer:
    def __init__(self, detector_params=None, wavelength=1.0):
        self.diff_status = DiffractometerStatus()
        self.wavelength = wavelength
        self.detector_params = detector_params or {}
        
    def update_status(self, **kwargs):
        """Update one or more attributes of the diffractometer status."""
        for attr, value in kwargs.items():
            if hasattr(self.diff_status, attr):
                setattr(self.diff_status, attr, value)
            else:
                valid_attrs = vars(self.diff_status).keys()
                raise ValueError(f"Invalid attribute: {attr}. Valid attributes are: {valid_attrs}")
    
    # Placeholder for your simulation method
    def simulate(self):
        # This would run your actual simulation with the current parameters
        # Return data for your plots
        return {
            'plotly_data': {'x': np.linspace(0, 10, 100), 
                           'y': np.sin(np.linspace(0, 10, 100) + self.diff_status.delta/50)},
            'mpl_data1': np.random.rand(10, 10) * self.diff_status.phi/10,
            'mpl_data2': np.random.rand(10, 10) * self.diff_status.chi/10,
            'mpl_data3': np.random.rand(10, 10) * self.diff_status.eta/10,
            'mpl_data4': np.random.rand(10, 10) * self.diff_status.mu/10
        }

# Panel-based GUI controller class
class DiffractometerGUI(param.Parameterized):
    # Parameters that will appear in the controls table
    distance = param.Number(400.0, bounds=(100, 500), step=10.0, doc="Detector distance (mm)")
    delta = param.Number(0.0, bounds=(0, 360), step=0.1, doc="Delta angle (degrees)")
    nu = param.Number(0.0, bounds=(0, 360), step=0.1, doc="Nu angle (degrees)")
    phi = param.Number(0.0, bounds=(0, 360), step=0.1, doc="Phi angle (degrees)")
    chi = param.Number(0.0, bounds=(0, 360), step=0.1, doc="Chi angle (degrees)")
    eta = param.Number(0.0, bounds=(0, 360), step=0.1, doc="Eta angle (degrees)")
    mu = param.Number(0.0, bounds=(0, 360), step=0.1, doc="Mu angle (degrees)")
    
    # Button to trigger simulation update
    update_button = param.Action(lambda x: x.param.trigger('update_button'), doc="Run Simulation")
    
    def __init__(self, **params):
        super().__init__(**params)
        self.diffractometer = Diffractometer()
        
        # Initialize all the plots
        self._init_plots()
    
    def _init_plots(self):
        # Create initial plotly figure (top left)
        self.plotly_fig = go.FigureWidget()
        self.plotly_fig.add_scatter(x=[0, 1], y=[0, 1], mode='lines')
        self.plotly_fig.update_layout(
            xaxis_title="2θ (degrees)",
            yaxis_title="Intensity",
            height=400
        )
        
        # Initial dummy data
        self.update_plots()
    
    def _update_diffractometer(self):
        """Update the diffractometer with current parameter values"""
        self.diffractometer.update_status(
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
        
        # Run the simulation to get updated data
        sim_data = self.diffractometer.simulate()
    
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
            },
            show_name=True,
            # default_layout=pn.Row,
            name='Parameters',
            sizing_mode='stretch_both'
        )
        
        # Create grid layout
        # layout = pn.GridSpec(height=800, width=1200)
        layout = pn.GridSpec(sizing_mode='stretch_width', height_policy='max', width_policy='max')
        
        # Add the main plotly figure (top left, spanning multiple rows and columns)
        layout[0:2, 0:3] = pn.pane.Plotly(self.plotly_fig, height=400, sizing_mode='stretch_both')
        
        # Add the matplotlib figures (bottom row, 3 columns)
        layout[2, 0] = pn.pane.Plotly(self.plotly_fig, height=400, sizing_mode='stretch_both')
        layout[2, 1] = pn.pane.Plotly(self.plotly_fig, height=400, sizing_mode='stretch_both')
        layout[2, 2] = pn.pane.Plotly(self.plotly_fig, height=400, sizing_mode='stretch_both')


        # Add the rightmost plot and parameter controls
        # layout[0:2, 3] = pn.pane.Matplotlib(self.mpl_fig4, height=400, sizing_mode='stretch_both')
        layout[0:2, 3] = pn.pane.Plotly(self.plotly_fig, height=400, sizing_mode='stretch_both')
        layout[2, 3] = param_widgets
        
        return layout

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