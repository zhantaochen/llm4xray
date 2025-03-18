import numpy as np
from pymatgen.core.structure import Structure

dummy_structure = Structure.from_spacegroup("P6/mmm", 
                                            [[2.46, 0, 0], [-1.23, 2.13, 0], [0, 0, 20]], 
                                            ["C"], [[0, 0, 0]]
                                            )  # Default to graphene if None

class Sample:
    def __init__(
        self,
        structure: Structure | str = None,
        orientation: np.ndarray = None,
        size: tuple = None,
    ):
        if structure is None:
            structure = dummy_structure
            self.structure = structure
        elif isinstance(structure, str):
            structure = Structure.from_file(structure)
            self.structure = structure
        elif isinstance(structure, Structure):
            self.structure = structure
        else:
            raise ValueError("Invalid structure input")
        
        if orientation is None:
            orientation = np.eye(3)
        self.orientation = orientation
        
        if size is None:
            size = (1.0, 1.0, 1.0)
        self.size = size
        
        self.volume = np.prod(self.size)