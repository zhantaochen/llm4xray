import abc
import numpy as np

from llm4xray.xrayexpt.beam import Beam
from llm4xray.xrayexpt.diffractometer import Diffractometer
from llm4xray.xrayexpt.sample import Sample
from llm4xray.xrayexpt.xrd import TorchXRDCalculator
from llm4xray.xrayexpt.image import DetectorImage
from llm4xray.xrayexpt.roi import ROI



class XrayExperiment:
    
    def __init__(self, beam_params: dict=None, diffractometer_params: dict=None, sample_params: dict=None):
        self._default_beam_params = {
            'energy': 1.0, # keV
            'wavelength': None, # Angstrom
            'flux': 1e9, # photons/s
            'size': 0.2, # mm of FWHM
        }
        self._default_diffractometer_params = {
            'npix_x': 128,
            'npix_z': 128,
            'size_x': 100.0, # mm
            'size_z': 100.0, # mm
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
            energy=self.beam_params['energy'],
            wavelength=self.beam_params['wavelength'],
            size=self.beam_params['size'],
            flux=self.beam_params['flux'],
        )
    
    def _setup_diffractometer(self):
        self.diffractometer = Diffractometer(
            detector_params=self.diffractometer_params,
            wavelength=self.beam.wavelength,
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
        self.roi = ROI(
            x_max=self.diffractometer_params['npix_x']-1,
            z_max=self.diffractometer_params['npix_z']-1,
        )
        
    def set_roi(self, **kwargs):
        self.roi.update(**kwargs)
        return self.roi.get_current_roi()

    def umv(self, **kwargs):
        self.diffractometer.update_diff_status(**kwargs)
        return self.diffractometer.get_current_diffractometer_status()
        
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
        
    def meas(self, exposure_time: float=1.0):
        """
        Measure the sample and return the detector image.
        Args:
            exposure_time (float): exposure time in seconds
        Returns:
            image (ndarray): the measured image
        """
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
        return image.get_image()
    
    def wh(self):
        return self.diffractometer.get_current_diffractometer_status()
    
    def scan(self, param, scan_start, scan_end, num_points=20, exposure_time=1.0):
        """
        Perform a scan on the specified parameter.
        Args:
            param (str): the parameter to scan
            scan_min (float): the minimum value of the parameter
            scan_max (float): the maximum value of the parameter
            num_points (int): the number of points to scan
        Returns:
            scan_params (list): list of scan parameters
            scan_results (list): list of scan results
        """
        scan_params = np.linspace(scan_start, scan_end, num_points).tolist()
        scan_results = []
        for param_value in scan_params:
            self.umv(**{param: param_value})
            image = self.get_detector_image().get_image()
            intensity = float(image[self.roi.roi_x_min:self.roi.roi_x_max, self.roi.roi_z_min:self.roi.roi_z_max].sum())
            scan_results.append(intensity)
        self.last_scan = {
            'param_name': param,
            'scan_params': scan_params,
            'scan_results': scan_results,
        }
        return self
    
    def pa(self):
        """ Print All the parameters of the experiment 
        
        """
    
        pass