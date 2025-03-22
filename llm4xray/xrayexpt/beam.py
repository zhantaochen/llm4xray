from dataclasses import dataclass

KEV_x_ANGSTROM = 12.39841662513396

# @dataclass
class Beam:
    # _wavelength: float = None  # Wavelength of the beam in Angstrom
    # _energy: float = None      # Energy of the beam in keV
    # size: float = 0.2          # Size of the beam in mm
    # flux: float = 1e9          # Flux of the beam in photons/s

    def __init__(self, energy: float=None, wavelength: float=None, size: float=0.2, flux: float=1e9):
        self._wavelength = wavelength
        self._energy = energy
        self.size = size
        self.flux = flux
        self.__post_init__()

    def __post_init__(self):
        if self._wavelength is not None and self._energy is None:
            self._energy = KEV_x_ANGSTROM / self._wavelength
        elif self._energy is not None and self._wavelength is None:
            self._wavelength = KEV_x_ANGSTROM / self._energy
        elif self._wavelength is None and self._energy is None:
            raise ValueError("Either wavelength or energy must be provided.")
        # If both are provided, ensure they are consistent
        elif not abs(self._energy - KEV_x_ANGSTROM / self._wavelength) < 1e-6:
            raise ValueError("Provided wavelength and energy are inconsistent.")

    @property
    def wavelength(self):
        return self._wavelength

    @wavelength.setter
    def wavelength(self, value):
        self._wavelength = value
        self._energy = KEV_x_ANGSTROM / value

    @property
    def energy(self):
        return self._energy

    @energy.setter
    def energy(self, value):
        self._energy = value
        self._wavelength = KEV_x_ANGSTROM / value

    def __str__(self):
        return (f"Beam(wavelength={self.wavelength:.4f} Å, energy={self.energy:.4f} keV, "
                f"size={self.size} mm, flux={self.flux} photons/s)")