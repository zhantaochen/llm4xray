import numpy as np
from pymatgen.core.structure import Structure, Lattice

import os
from pathlib import Path

# Get the absolute path of the current script
script_path = Path(__file__).resolve()

# Get the parent directory
parent_dir = script_path.parent

# Get the grandparent directory (parent of parent)
grandparent_dir = script_path.parent.parent

print("Current script path:", script_path)
print("Parent directory:", parent_dir)
print("Grandparent directory:", grandparent_dir)

# Convert to absolute path if needed (though resolve() already does this)
absolute_parent = parent_dir.absolute()
print("Absolute parent path:", absolute_parent)

dummy_structure = Structure.from_file(os.path.join(absolute_parent, "assets", "mp-19807.cif"))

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
        
    def __repr__(self):
        orientation_str = "\n".join(
            [" ".join(f"{val:10.4f}" for val in row) for row in self.orientation]
        )
        info = (
            "Sample Parameters:\n"
            "-------------------\n"
            f"Structure:\n{self.structure}\n\n"
            "Orientation Matrix:\n"
            f"{orientation_str}\n\n"
            f"Size (mm): {self.size}\n"
            f"Volume (mm³): {self.volume:.2f}\n"
        )
        return info