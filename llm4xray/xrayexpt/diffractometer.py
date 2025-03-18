import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .visulize import visualize_detector_position, visualize_detector_q_vectors

class Diffractometer(torch.nn.Module):
    def __init__(self, detector_params, wavelength=1.0):
        super().__init__()
        
        self.register_buffer('ki_direction', torch.tensor([0.0, 1.0, 0.0]))
        self.wavelength = wavelength

        self.detector_params = detector_params
        
        self.npix_x = detector_params.get('npix_x', 128) # number of horizontal pixels
        self.npix_y = detector_params.get('npix_y', 128) # number of vertical pixels
        self.size_x = detector_params.get('size_x', 100.0) # mm
        self.size_y = detector_params.get('size_y', 100.0) # mm
        self.set_pixel_real_positions()

        distance = detector_params.get('distance', 1000.0) # mm
        ang_delta = detector_params.get('ang_delta', 0.0)
        ang_nu = detector_params.get('ang_nu', 0.0)

        self.beam_stop_radius = detector_params.get('beam_stop_radius', 3.0) # mm
        self.beam_stop_distance = detector_params.get('beam_stop_distance', 0.9 * distance) # mm
        self.beam_stop_crit_ang = np.rad2deg(
            np.arctan(self.beam_stop_radius / self.beam_stop_distance)
        )

        self.set_detector_position(delta=ang_delta, nu=ang_nu, distance=distance)
        self.set_sample_orientation()
        print(self)

    def __repr__(self):
        info = (
            f"Detector Parameters:\n"
            f"  Number of Pixels: {self.npix_x} x {self.npix_y}\n"
            f"  Size: {self.size_x} mm x {self.size_y} mm\n"
            f"  Distance: {self.distance} mm\n"
            f"  Angles: delta={self.ang_delta} deg, nu={self.ang_nu} deg\n"
            f"  Beam Stop: radius={self.beam_stop_radius} mm, distance={self.beam_stop_distance} mm\n"
        )
        return info

    def set_pixel_real_positions(self,):
        pos_x = (self.size_x / self.npix_x) * (torch.arange(self.npix_x) - self.npix_x / 2 + 0.5)
        pos_y = (self.size_y / self.npix_y) * (torch.arange(self.npix_y) - self.npix_y / 2 + 0.5)
        self.register_buffer('r_2d', torch.stack(torch.meshgrid(pos_x, pos_y, indexing='ij'), dim=-1))
        self.register_buffer('r_3d', torch.stack(
            [self.r_2d[...,0], torch.zeros_like(self.r_2d[...,0]), self.r_2d[...,1]],
            dim=-1
        ))

    def set_beam_stop(self, kf_directions):
        ang_kf_from_ki = kf_directions[...,1].squeeze().clamp(-1.0,1.0).acos().rad2deg()
        beam_stop_mask = ang_kf_from_ki < self.beam_stop_crit_ang
        self.beam_stop_mask = beam_stop_mask

    def set_detector_position(
            self, 
            delta=None, 
            nu=None, 
            distance=None, 
            verbose=False):
        if delta is not None:
            self.ang_delta = delta
        if nu is not None:
            self.ang_nu = nu
        if distance is not None:
            self.distance = distance

        delta = torch.tensor(self.ang_delta).deg2rad().to(self.ki_direction)
        nu = torch.tensor(self.ang_nu).deg2rad().to(self.ki_direction)

        if verbose:
            print(f"Detector position set to delta={self.ang_delta} deg, nu={self.ang_nu} deg, distance={self.distance} mm")

        self.register_buffer(
            'R_Delta', 
            torch.tensor([
                [ torch.cos(delta), torch.sin(delta), 0.0],
                [-torch.sin(delta), torch.cos(delta), 0.0],
                [0.0, 0.0, 1.0]
            ])
        )

        self.register_buffer(
            'R_Nu', 
            torch.tensor([
                [1.0, 0.0, 0.0],
                [0.0, torch.cos(nu), -torch.sin(nu)],
                [0.0, torch.sin(nu),  torch.cos(nu)]
            ])
        )

        self.register_buffer(
            'R_detector',
            torch.matmul(self.R_Nu, self.R_Delta)
        )

        self.detector_direction = torch.matmul(torch.matmul(self.R_Nu, self.R_Delta), self.ki_direction)
        self.detector_position  = self.detector_direction * self.distance

        self.r_3d_cur = self.r_3d @ self.R_detector.T + self.detector_position

        # scattered wave vector in the lab frame
        self.kf_direction = self.r_3d_cur / self.r_3d_cur.norm(dim=-1, keepdim=True)
        ki_direction = self.ki_direction.clone()
        while ki_direction.ndim < self.kf_direction.ndim:
            ki_direction = ki_direction.unsqueeze(0)
        # q vector in the lab frame
        self.q_vectors = 2 * np.pi / self.wavelength * (self.kf_direction - ki_direction)
        # compute the mask for the beam stop
        self.set_beam_stop(self.kf_direction)

    def set_sample_orientation(self, phi=None, chi=None, eta=None, mu=None):
        if phi is not None:
            self.phi = phi
        elif hasattr(self, 'phi'):
            pass
        else:
            self.phi = 0.0
        
        if chi is not None:
            self.chi = chi
        elif hasattr(self, 'chi'):
            pass
        else:
            self.chi = 0.0

        if eta is not None:
            self.eta = eta
        elif hasattr(self, 'eta'):
            pass
        else:
            self.eta = 0.0

        if mu is not None:
            self.mu = mu
        elif hasattr(self, 'mu'):
            pass
        else:
            self.mu = 0.0

        phi = torch.tensor(self.phi).deg2rad().to(self.ki_direction)
        chi = torch.tensor(self.chi).deg2rad().to(self.ki_direction)
        eta = torch.tensor(self.eta).deg2rad().to(self.ki_direction)
        mu = torch.tensor(self.mu).deg2rad().to(self.ki_direction)

        self.register_buffer(
            'R_phi',
            torch.tensor([
                [ torch.cos(phi), torch.sin(phi), 0.0],
                [-torch.sin(phi), torch.cos(phi), 0.0],
                [0.0, 0.0, 1.0]
            ])
        )

        self.register_buffer(
            'R_chi',
            torch.tensor([
                [ torch.cos(chi), 0.0, torch.sin(chi)],
                [0.0, 1.0, 0.0],
                [-torch.sin(chi), 0.0, torch.cos(chi)]
            ])
        )

        self.register_buffer(
            'R_eta',
            torch.tensor([
                [ torch.cos(eta), torch.sin(eta), 0.0],
                [-torch.sin(eta), torch.cos(eta), 0.0],
                [0.0, 0.0, 1.0]
            ])
        )

        self.register_buffer(
            'R_mu',
            torch.tensor([
                [1.0, 0.0, 0.0],
                [0.0, torch.cos(mu), -torch.sin(mu)],
                [0.0, torch.sin(mu),  torch.cos(mu)]
            ])
        )

        self.register_buffer(
            'R_sample',
            torch.matmul(torch.matmul(torch.matmul(self.R_phi, self.R_chi), self.R_eta), self.R_mu)
        )

        # q vector in the sample frame
        self.q_vectors_sample = torch.matmul(
            self.q_vectors,
            self.R_sample
        )

    def visualize_detector_position(self,):
        visualize_detector_position(self.r_3d_cur.detach().cpu().numpy(), 
                           self.detector_position.detach().cpu().numpy(), 
                           self.R_detector.detach().cpu().numpy())
        
    def visualize_detector_q_vectors(self,):
        visualize_detector_q_vectors(self.q_vectors_sample.detach().cpu().numpy())