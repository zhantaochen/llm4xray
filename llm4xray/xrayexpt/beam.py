from dataclasses import dataclass

@dataclass
class Sample:
    wavelength: float = 1.0  # Wavelength of the beam in Angstrom
    size: float = 0.2        # Size of the beam in mm
    flux: float = 1e9        # Flux of the beam in photons/s

    def __str__(self):
        return f"Beam(wavelength={self.wavelength} nm, size={self.size} mm, flux={self.flux} photons/s)"