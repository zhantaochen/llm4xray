import numpy as np
from pymatgen.core.structure import Structure, Lattice

import os
from pathlib import Path

import scipy.spatial.transform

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

def rotate_structure(structure, rotation_matrix):
    """
    Create a rotated copy of a pymatgen Structure.
    
    Args:
        structure: pymatgen Structure object
        rotation_matrix: 3x3 numpy array representing the rotation
    
    Returns:
        rotated_structure: new Structure with rotated lattice
    """
    # Get the original lattice matrix (3x3, each row is a lattice vector)
    original_lattice_matrix = structure.lattice.matrix
    
    # Apply rotation: new_lattice = R @ original_lattice^T, then transpose back
    # This rotates each lattice vector
    rotated_lattice_matrix = (rotation_matrix @ original_lattice_matrix.T).T
    
    # Create new structure with rotated lattice
    # The atomic positions remain the same in fractional coordinates
    rotated_structure = Structure(
        lattice=rotated_lattice_matrix,
        species=structure.species,
        coords=structure.frac_coords,  # Keep fractional coordinates the same
        coords_are_cartesian=False
    )
    
    return rotated_structure

def process_angles(orientation_config):
    angles = []
    for angle in orientation_config['angles']:
        if angle == 'random':
            # Generate a random angle between 0 and 360 degrees
            angles.append(np.random.uniform(0, 360))
        elif isinstance(angle, (int, float)):
            angles.append(angle)
        else:
            # Optional: handle other unexpected types
            raise ValueError(f"Unexpected angle type: {type(angle)}. Expected 'random', int, or float.")
    
    return np.array(angles)

def get_initial_orientation(reciprocal_lattice):
    """
    Calculate the orientation matrix U that is defined as rotating from the "origin" reciprocal lattice (in diffcalc's convention) such that:
    - a* along x-axis
    - b* in x-y plane
    - c* by right-hand rule
    
    Parameters:
    -----------
    recip_lattice : numpy.ndarray
        3x3 matrix where each row is a reciprocal lattice vector [a*; b*; c*]
        
    Returns:
    --------
    U : numpy.ndarray
        3x3 rotation matrix representing the initial orientation (i.e., the one defined when loading its cif)
    """
    # Extract the reciprocal lattice vectors
    a_star = reciprocal_lattice[0]
    
    # Normalize a*
    a_star_norm = a_star / np.linalg.norm(a_star)
    
    # Calculate a vector in the x-y plane perpendicular to a*
    # This is needed to keep b* in the x-y plane
    temp = np.array([0, 0, 1])
    b_temp = np.cross(temp, a_star_norm)
    b_temp = b_temp / np.linalg.norm(b_temp)
    
    # Calculate the third axis to complete the orthonormal basis
    c_temp = np.cross(a_star_norm, b_temp)
    c_temp = c_temp / np.linalg.norm(c_temp)
    
    # Create the target orthonormal basis (where we want these vectors to end up)
    
    # Source basis (orthonormal basis constructed from reciprocal lattice)
    source_basis = np.vstack((a_star_norm, b_temp, c_temp))
    
    U = source_basis.T
    
    return U


class Sample:
    def __init__(
        self,
        structure: Structure | str = None,
        true_structure: Structure = None,
        orientation: dict = None,
        size: tuple = None,
        multi_grain: dict = None,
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
        
        if true_structure is None:
            self.true_structure = self.structure
        elif isinstance(true_structure, str):
            true_structure = Structure.from_file(true_structure)
            self.true_structure = true_structure
        elif isinstance(true_structure, Structure):
            self.true_structure = true_structure
        else:
            raise ValueError("Invalid true_structure input")
        
        # initiate the user defined orientation
        # this is defined 
        if orientation is None:
            orientation = np.eye(3)
        else:
            angles_deg = process_angles(orientation)
            orientation = scipy.spatial.transform.Rotation.from_euler(orientation['convention'], 
                                                                      np.deg2rad(angles_deg)
                                                                      ).as_matrix()

        # user defined orientation
        # this is the one that is used for actually calculating peak intensities
        self.orientation = orientation

        # get the initial orientation in diffcalc's convention
        self.orientation_relative = get_initial_orientation(self.true_structure.lattice.reciprocal_lattice.matrix)
        # get the complete orientation matrix in diffcalc's convention
        # this is only used for evaluating the orientation estimation accuracy
        self.orientation_diffcalc = np.matmul(self.orientation, self.orientation_relative)

        if size is None:
            size = (1.0, 1.0, 1.0)
        self.size = size
        
        self.volume = np.prod(self.size)
        
        if multi_grain is None:
            self.multi_grain = None
        else:
            self.multi_grain = multi_grain
            self.multi_grain_orientations = {}
            self.multi_grain_structures = {}
            for grain_id, grain in multi_grain.items():
                angles_deg = process_angles(grain['orientation'])
                self.multi_grain_orientations[grain_id] = scipy.spatial.transform.Rotation.from_euler(
                    grain['orientation']['convention'], 
                    np.deg2rad(angles_deg)
                ).as_matrix()
                _structure = self.true_structure.copy()
                self.multi_grain_structures[grain_id] = rotate_structure(
                    _structure, 
                    self.multi_grain_orientations[grain_id]
                )
                
        
    def __repr__(self, return_true=False):
        if return_true:
            structure = self.true_structure
        else:
            structure = self.structure
        orientation_str = "\n".join(
            [" ".join(f"{val:10.4f}" for val in row) for row in self.orientation]
        )
        info = (
            "Sample Parameters:\n"
            "-------------------\n"
            f"Structure:\n{structure}\n\n"
            "Orientation Matrix:\n"
            f"{orientation_str}\n\n"
            f"Size (mm): {self.size}\n"
            f"Volume (mm³): {self.volume:.2f}\n"
        )
        return info