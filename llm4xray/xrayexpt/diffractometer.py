import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from llm4xray.xrayexpt.visulize import visualize_detector_position, visualize_detector_q_vectors, \
    visualize_detector_q_vectors_by_axis, visualize_detector_q_vectors_mpl
from dataclasses import dataclass, field

def valid_angle_value(value, value_min, value_max):
    """
    Check if the angle value is within the specified range.
    
    Parameters:
    ----------
    value : float
        The angle value to check.
    value_min : float
        Minimum value of the range within -180 and 180 degrees.
    value_max : float
        Maximum value of the range within -180 and 180 degrees.
    
    Returns:
    -------
    bool
        True if the value is within the range, False otherwise.
    """
    value_min = clamp_value(value_min, -180.0, value_max)
    value_max = clamp_value(value_max, value_min, 180.0)
    value_wrapped = wrap_angle(value)
    return value_min <= value_wrapped < value_max

def wrap_angle(angle):
    """
    Wrap angle to the range [-180, 180) degrees.
    
    Parameters:
    ----------
    angle : float
        Angle in degrees.
    
    Returns:
    -------
    float
        Wrapped angle in degrees.
    """
    return (angle + 180) % 360 - 180

def clamp_value(value, value_min, value_max):
    """
    Clamp a value to a specified range.
    
    Parameters:
    ----------
    value : float
        The value to clamp.
    value_min : float
        Minimum value of the range.
    value_max : float
        Maximum value of the range.
    
    Returns:
    -------
    float
        Clamped value.
    """
    return max(value_min, min(value, value_max))

@dataclass
class BeamStop:
    radius: float = 3.0
    distance: float = 360.0

class DiffractometerStatus:
    def __init__(
        self,
        distance: float = 400.0,
        delta: float = 0.0,
        nu: float = 0.0,
        phi: float = 0.0,
        chi: float = 0.0,
        eta: float = 0.0,
        mu: float = 0.0,
        distance_range: tuple = (0.0, 1000.0),
        delta_range: tuple = (-180.0, 180.0),
        nu_range: tuple = (-180.0, 180.0),
        phi_range: tuple = (-180.0, 180.0),
        chi_range: tuple = (-180.0, 180.0),
        eta_range: tuple = (-180.0, 180.0),
        mu_range: tuple = (-180.0, 180.0),
        delta_sigma: float = 0.0,  # misalignment for delta, basically adding a fixed random value ~ N(0, sigma_delta)
        nu_sigma: float = 0.0,     # misalignment for nu
        phi_sigma: float = 0.0,    # misalignment for phi
        chi_sigma: float = 0.0,    # misalignment for chi
        eta_sigma: float = 0.0,    # misalignment for eta
        mu_sigma: float = 0.0,     # misalignment for mu
    ):
        self._distance = distance
        self._delta = delta
        self._nu = nu
        self._phi = phi
        self._chi = chi
        self._eta = eta
        self._mu = mu

        self.distance_range = distance_range
        self.delta_range = delta_range
        self.nu_range = nu_range
        self.phi_range = phi_range
        self.chi_range = chi_range
        self.eta_range = eta_range
        self.mu_range = mu_range

        # Generate fixed misalignment values during initialization
        self.delta_diff = np.random.normal(0, delta_sigma) if delta_sigma > 0 else 0.0
        self.nu_diff = np.random.normal(0, nu_sigma) if nu_sigma > 0 else 0.0
        self.phi_diff = np.random.normal(0, phi_sigma) if phi_sigma > 0 else 0.0
        self.chi_diff = np.random.normal(0, chi_sigma) if chi_sigma > 0 else 0.0
        self.eta_diff = np.random.normal(0, eta_sigma) if eta_sigma > 0 else 0.0
        self.mu_diff = np.random.normal(0, mu_sigma) if mu_sigma > 0 else 0.0
    
    # Property getters/setters for the nominal angles (what users see)
    @property
    def distance(self):
        return self._distance
    @distance.setter
    def distance(self, value):
        self._distance = float(clamp_value(value, *self.distance_range))
    
    @property
    def delta(self):
        return self._delta
    @delta.setter
    def delta(self, value):
        self._delta = float(clamp_value(wrap_angle(value), *self.delta_range))
    
    @property
    def nu(self):
        return self._nu
    @nu.setter
    def nu(self, value):
        self._nu = float(clamp_value(wrap_angle(value), *self.nu_range))
    
    @property
    def phi(self):
        return self._phi
    @phi.setter
    def phi(self, value):
        self._phi = float(clamp_value(wrap_angle(value), *self.phi_range))
    
    @property
    def chi(self): 
        return self._chi
    @chi.setter
    def chi(self, value):
        self._chi = float(clamp_value(wrap_angle(value), *self.chi_range))
    
    @property
    def eta(self):
        return self._eta
    @eta.setter
    def eta(self, value):
        self._eta = float(clamp_value(wrap_angle(value), *self.eta_range))
    
    @property
    def mu(self):
        return self._mu
    @mu.setter
    def mu(self, value):
        self._mu = float(clamp_value(wrap_angle(value), *self.mu_range))
    
    # Private methods to get the actual angles (with misalignments applied)
    def _actual_delta(self):
        return self._delta + self.delta_diff
    
    def _actual_nu(self):
        return self._nu + self.nu_diff
    
    def _actual_phi(self):
        return self._phi + self.phi_diff
    
    def _actual_chi(self):
        return self._chi + self.chi_diff
    
    def _actual_eta(self):
        return self._eta + self.eta_diff
    
    def _actual_mu(self):
        return self._mu + self.mu_diff
    
    # Modified rotation matrix properties that use the actual angles with misalignments
    @property
    def R_nu(self):
        nu = torch.tensor(self._actual_nu()).deg2rad()
        R_nu = torch.tensor([
            [1.0, 0.0, 0.0],
            [0.0, torch.cos(nu), -torch.sin(nu)],
            [0.0, torch.sin(nu),  torch.cos(nu)]
        ])
        return R_nu.float()
    
    @property
    def R_delta(self):
        delta = torch.tensor(self._actual_delta()).deg2rad()
        R_delta = torch.tensor([
            [ torch.cos(delta), torch.sin(delta), 0.0],
            [-torch.sin(delta), torch.cos(delta), 0.0],
            [0.0, 0.0, 1.0]
        ])
        return R_delta.float()

    
    @property
    def R_detector(self):
        return torch.matmul(self.R_nu, self.R_delta)
    
    @property
    def R_phi(self):
        phi = torch.tensor(self._actual_phi()).deg2rad()
        R_phi = torch.tensor([
            [ torch.cos(phi), torch.sin(phi), 0.0],
            [-torch.sin(phi), torch.cos(phi), 0.0],
            [0.0, 0.0, 1.0]
        ])
        return R_phi.float()
    
    @property
    def R_chi(self):
        chi = torch.tensor(self._actual_chi()).deg2rad()
        R_chi = torch.tensor([
            [ torch.cos(chi), 0.0, torch.sin(chi)],
            [0.0, 1.0, 0.0],
            [-torch.sin(chi), 0.0, torch.cos(chi)]
        ])
        return R_chi.float()
    
    @property
    def R_eta(self):
        eta = torch.tensor(self._actual_eta()).deg2rad()
        R_eta = torch.tensor([
            [ torch.cos(eta), torch.sin(eta), 0.0],
            [-torch.sin(eta), torch.cos(eta), 0.0],
            [0.0, 0.0, 1.0]
        ])
        return R_eta.float()
    
    @property
    def R_mu(self):
        mu = torch.tensor(self._actual_mu()).deg2rad()
        R_mu = torch.tensor([
            [1.0, 0.0, 0.0],
            [0.0, torch.cos(mu), -torch.sin(mu)],
            [0.0, torch.sin(mu),  torch.cos(mu)]
        ])
        return R_mu.float()
    
    @property
    def R_sample(self):
        return torch.matmul(self.R_mu, torch.matmul(self.R_eta, torch.matmul(self.R_chi, self.R_phi)))

    # def get_q_vectors_sample(self, cur_q_vectors):
    #     return torch.matmul(cur_q_vectors, self.R_sample)
    def get_q_vectors_sample(self, cur_q_vectors, R_U=None):
        if R_U is None:
            R_sample = self.R_sample
        else:
            # Basically attaching the U matrix to the M@H@X@Phi matrix
            # so it is now R_sample = M @ H @ X @ Phi @ U
            R_sample = torch.matmul(self.R_sample, R_U.to(self.R_sample))
        return torch.matmul(cur_q_vectors, R_sample)

@dataclass
class Detector:
    npix_x: int = 128
    npix_z: int = 128
    size_x: float = 100.0
    size_z: float = 100.0

class Diffractometer(torch.nn.Module):
    def __init__(self, detector_params, sample_orientation=None, wavelength=1.0):
        super().__init__()
        
        self.register_buffer('ki_direction', torch.tensor([0.0, 1.0, 0.0]))
        self._wavelength = wavelength

        if sample_orientation is None:
            self.register_buffer('R_U', torch.eye(3))
        else:
            self.register_buffer('R_U', torch.tensor(sample_orientation).float())

        self.detector_params = detector_params
        
        npix_x = detector_params.get('npix_x', 128) # number of horizontal pixels
        npix_z = detector_params.get('npix_z', 128) # number of vertical pixels
        size_x = detector_params.get('size_x', 100.0) # mm
        size_z = detector_params.get('size_z', 100.0) # mm
        self.detector = Detector(npix_x=npix_x, npix_z=npix_z, size_x=size_x, size_z=size_z)
        self.set_pixel_real_positions()

        distance = detector_params.get('distance', 400.0) # mm
        delta = detector_params.get('delta', 0.0)
        nu = detector_params.get('nu', 0.0)
        phi = detector_params.get('phi', 0.0)
        chi = detector_params.get('chi', 0.0)
        eta = detector_params.get('eta', 0.0)
        mu = detector_params.get('mu', 0.0)

        delta_sigma = detector_params.get('delta_sigma', 0.0)
        nu_sigma = detector_params.get('nu_sigma', 0.0)
        phi_sigma = detector_params.get('phi_sigma', 0.0)
        chi_sigma = detector_params.get('chi_sigma', 0.0)
        eta_sigma = detector_params.get('eta_sigma', 0.0)
        mu_sigma = detector_params.get('mu_sigma', 0.0)

        delta_range = detector_params.get('delta_range', (-180.0, 180.0))
        nu_range = detector_params.get('nu_range', (-180.0, 180.0))
        phi_range = detector_params.get('phi_range', (-180.0, 180.0))
        chi_range = detector_params.get('chi_range', (-180.0, 180.0))
        eta_range = detector_params.get('eta_range', (-180.0, 180.0))
        mu_range = detector_params.get('mu_range', (-180.0, 180.0))
        distance_range = detector_params.get('distance_range', (0.0, 1000.0))

        self.diff_status = DiffractometerStatus(
            distance=distance, delta=delta, nu=nu, phi=phi, chi=chi, eta=eta, mu=mu,
            delta_sigma=delta_sigma, nu_sigma=nu_sigma, phi_sigma=phi_sigma,
            chi_sigma=chi_sigma, eta_sigma=eta_sigma, mu_sigma=mu_sigma,
            delta_range=delta_range, nu_range=nu_range, phi_range=phi_range,
            chi_range=chi_range, eta_range=eta_range, mu_range=mu_range,
            distance_range=distance_range
        )

        self.beam_stop_radius = detector_params.get('beam_stop_radius', 3.0) # mm
        self.beam_stop_distance = detector_params.get('beam_stop_distance', 0.9 * distance) # mm
        self.beam_stop_crit_ang = np.rad2deg(
            np.arctan(self.beam_stop_radius / self.beam_stop_distance)
        )

        self.update()

    def __repr__(self):
        info = (
            f"Diffractometer:\n"
            f"  Number of Pixels: {self.detector.npix_x} x {self.detector.npix_z}\n"
            f"  Size: {self.detector.size_x} mm x {self.detector.size_z} mm\n"
            f"  Beam Stop: radius = {self.beam_stop_radius} mm, distance = {self.beam_stop_distance} mm\n"
            f"  Distance: {self.diff_status.distance} mm\n"
            f"  Angles: delta = {self.diff_status.delta:7.3f} deg, nu  = {self.diff_status.nu:7.3f} deg\n"
            f"          phi   = {self.diff_status.phi:7.3f} deg, chi = {self.diff_status.chi:7.3f} deg\n"
            f"          eta   = {self.diff_status.eta:7.3f} deg, mu  = {self.diff_status.mu:7.3f} deg\n"
        )
        return info

    @property
    def wavelength(self):
        return self._wavelength
    
    @wavelength.setter
    def wavelength(self, value):
        self._wavelength = value
        self.update()
    
    def update_diff_status(self, **kwargs):
        """
        Update one or more attributes of the diffractometer status.
        
        Parameters:
        ----------
        **kwargs : keyword arguments
            Any combination of DiffractometerStatus attributes to update.
            Supported parameters: distance, delta, nu, phi, chi, eta, mu
        
        Returns:
        -------
        None
        
        Example:
        -------
        # Update single attribute
        diffractometer.update_status(delta=45.0)
        
        # Update multiple attributes at once
        diffractometer.update_status(distance=500.0, phi=90.0, chi=30.0)
        """
        for attr, value in kwargs.items():
            if hasattr(self.diff_status, attr):
                if valid_angle_value(value, *getattr(self.diff_status, f"{attr}_range")):
                    setattr(self.diff_status, attr, value)
                else:
                    raise ValueError(f"Invalid value for {attr}: {value}. Must be in range {getattr(self.diff_status, f'{attr}_range')}")
            else:
                valid_attrs = [attr for attr in self.diff_status.__annotations__.keys()]
                raise ValueError(f"Invalid attribute: {attr}. Valid attributes are: {valid_attrs}")
        self.update()
    
    def get_current_diffractometer_status(self):
        info = (
            f"Diffractometer:\n"
            f"  Number of Pixels: {self.detector.npix_x} x {self.detector.npix_z}\n"
            f"  Size: {self.detector.size_x} mm x {self.detector.size_z} mm\n"
            f"  Beam Stop: radius = {self.beam_stop_radius} mm, distance = {self.beam_stop_distance} mm\n"
            f"  Distance: {self.diff_status.distance} mm\n"
            f"  Angles: delta = {self.diff_status.delta:7.3f} deg, nu  = {self.diff_status.nu:7.3f} deg\n"
            f"          phi   = {self.diff_status.phi:7.3f} deg, chi = {self.diff_status.chi:7.3f} deg\n"
            f"          eta   = {self.diff_status.eta:7.3f} deg, mu  = {self.diff_status.mu:7.3f} deg\n"
        )
        return info

    def set_pixel_real_positions(self, ):
        pos_x = (self.detector.size_x / self.detector.npix_x) * (torch.arange(self.detector.npix_x) - self.detector.npix_x / 2 + 0.5)
        pos_y = (self.detector.size_z / self.detector.npix_z) * (torch.arange(self.detector.npix_z) - self.detector.npix_z / 2 + 0.5)
        self.register_buffer('r_2d', torch.stack(torch.meshgrid(pos_x, pos_y, indexing='ij'), dim=-1))
        self.register_buffer('r_3d', torch.stack(
            [self.r_2d[...,0], torch.zeros_like(self.r_2d[...,0]), self.r_2d[...,1]],
            dim=-1
        ))

    def set_beam_stop(self, cur_kf_directions):
        ang_kf_from_ki = cur_kf_directions[...,1].squeeze().clamp(-1.0,1.0).acos().rad2deg()
        beam_stop_mask = ang_kf_from_ki < self.beam_stop_crit_ang
        self.beam_stop_mask = beam_stop_mask

    def update(self, ):
        
        self.cur_detector_direction = torch.matmul(torch.matmul(self.diff_status.R_nu, self.diff_status.R_delta), self.ki_direction)
        self.cur_detector_position  = self.cur_detector_direction * self.diff_status.distance

        self.cur_r_3d = self.r_3d @ self.diff_status.R_detector.T + self.cur_detector_position

        # scattered wave vector in the lab frame
        self.cur_kf_direction = self.cur_r_3d / self.cur_r_3d.norm(dim=-1, keepdim=True)
        ki_direction = self.ki_direction.clone()
        while ki_direction.ndim < self.cur_kf_direction.ndim:
            ki_direction = ki_direction.unsqueeze(0)
        # q vector in the lab frame
        self.cur_q_vectors = 2 * np.pi / self.wavelength * (self.cur_kf_direction - ki_direction)
        # compute the mask for the beam stop
        self.set_beam_stop(self.cur_kf_direction)

        self.cur_q_vectors_sample = self.diff_status.get_q_vectors_sample(self.cur_q_vectors, R_U=self.R_U)

    def visualize_detector_position(self, show=True):
        return visualize_detector_position(self.cur_r_3d.detach().cpu().numpy(), 
                           self.cur_detector_position.detach().cpu().numpy(), 
                           self.diff_status.R_detector.detach().cpu().numpy(),
                           show=show)
    
    def visualize_detector_q_vectors(self,):
        return visualize_detector_q_vectors_mpl(self.cur_q_vectors_sample.detach().cpu().numpy())