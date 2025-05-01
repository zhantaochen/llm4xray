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
        orientation: dict = None,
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
        self.orientation_relative = get_initial_orientation(self.structure.lattice.reciprocal_lattice.matrix)
        # get the complete orientation matrix in diffcalc's convention
        # this is only used for evaluating the orientation estimation accuracy
        self.orientation_diffcalc = np.matmul(self.orientation, self.orientation_relative)

        if size is None:
            size = (1.0, 1.0, 1.0)
        self.size = size
        
        self.volume = np.prod(self.size)

    @property
    def structure_info(self, precision=4):    
        """
        Create a clean string representation of a pymatgen Structure object.
        Simplifies the output by removing periodic site information and cleaning up
        the lattice vector representation.
        
        Parameters:
        -----------
        structure : pymatgen.core.structure.Structure
            The pymatgen Structure object to process
        precision : int, default=6
            Number of decimal places for numerical values
            
        Returns:
        --------
        str
            Clean string representation of the structure
        """
        structure = self.structure
        # Extract lattice information
        a, b, c = structure.lattice.abc
        alpha, beta, gamma = structure.lattice.angles
        volume = structure.lattice.volume
        
        # Get lattice vectors and clean them up
        matrix = structure.lattice.matrix
        A = matrix[0]
        B = matrix[1]
        C = matrix[2]
        
        # Get chemical formula
        formula = structure.composition.reduced_formula
        
        # Build the output string
        lines = []
        lines.append(f"Structure Summary: {formula}")
        lines.append("Lattice")
        lines.append(f"    abc : {a:.{precision}f} {b:.{precision}f} {c:.{precision}f}")
        lines.append(f" angles : {alpha:.{precision}f} {beta:.{precision}f} {gamma:.{precision}f}")
        lines.append(f" volume : {volume:.{precision}f}")
        lines.append(f"      A : {A[0]:.{precision}f} {A[1]:.{precision}f} {A[2]:.{precision}f}")
        lines.append(f"      B : {B[0]:.{precision}f} {B[1]:.{precision}f} {B[2]:.{precision}f}")
        lines.append(f"      C : {C[0]:.{precision}f} {C[1]:.{precision}f} {C[2]:.{precision}f}")
        lines.append(f"    pbc : {structure.lattice.pbc[0]} {structure.lattice.pbc[1]} {structure.lattice.pbc[2]}")
        
        return "\n".join(lines)
        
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
        # info = (
        #     "Sample Parameters:\n"
        #     "-------------------\n"
        #     f"Structure:\n{self.structure}\n\n"
        #     f"Size (mm): {self.size}\n"
        #     f"Volume (mm³): {self.volume:.2f}\n"
        # )
        return info