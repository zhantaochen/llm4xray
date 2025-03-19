import abc
import numpy as np

from .beam import Beam
from .diffractometer import Diffractometer
from .sample import Sample
from .xrd import TorchXRDCalculator
from .image import DetectorImage

class XrayExperiment:
    
    def __init__(self, beam_params: dict=None, diffractometer_params: dict=None, sample_params: dict=None):
        self._default_beam_params = {
            'wavelength': 1.0, # Angstrom
            'flux': 1e9, # photons/s
            'size': 0.2, # mm of FWHM
        }
        self._default_diffractometer_params = {
            'npix_x': 128,
            'npix_y': 128,
            'size_x': 100.0, # mm
            'size_y': 100.0, # mm
            'distance': 1000.0, # mm
            'ang_delta': 0.0, # deg
            'ang_nu': 0.0, # deg
            'beam_stop_radius': 3.0, # mm
            'beam_stop_distance': 900.0, # mm
        }
        self._default_sample_params = {
            'structure': None,
            'orientation': np.eye(3),
            'size': (1.0, 1.0, 1.0), # mm
        }
        
        self.beam_params = self._default_beam_params.copy()
        if beam_params is not None:
            self.beam_params.update(beam_params)
        
        self.diffractometer_params = self._default_diffractometer_params.copy()
        if diffractometer_params is not None:
            self.diffractometer_params.update(diffractometer_params)
            
        self.sample_params = self._default_sample_params.copy()
        if sample_params is not None:
            self.sample_params.update(sample_params)
            
        self.setup()
    
    def _setup_beam(self):
        self.beam = Beam(
            wavelength=self.beam_params['wavelength'],
            size=self.beam_params['size'],
            flux=self.beam_params['flux'],
        )
    
    def _setup_diffractometer(self):
        self.diffractometer = Diffractometer(
            detector_params=self.diffractometer_params,
            wavelength=self.beam_params['wavelength'],
        )
    
    def _setup_sample(self):
        self.sample = Sample(
            structure=self.sample_params['structure'],
            orientation=self.sample_params['orientation'],
            size=self.sample_params['size'],
        )
    
    def setup(self):
        self._setup_beam()
        self._setup_diffractometer()
        self._setup_sample()
        self.xrd_calc_torch = TorchXRDCalculator(
            structure=self.sample.structure, wavelength=self.beam.wavelength,
        )
        
    def get_detector_image(self, exposure_time: float=1.0):
        q_vectors_sample = self.diffractometer.cur_q_vectors_sample
        intensity = self.xrd_calc_torch(
            q_vectors_sample, q_sigma=0.1
        )
        image = DetectorImage(
            intensity=intensity.detach().cpu().numpy(),
            q_vectors=q_vectors_sample.detach().cpu().numpy(),
            beam_stop=self.diffractometer.beam_stop_mask.detach().cpu().numpy(),
            exposure_time=exposure_time,
            effects='all'
        )
        return image