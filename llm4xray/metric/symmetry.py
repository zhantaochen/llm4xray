import numpy as np
from pymatgen.symmetry.analyzer import SpacegroupAnalyzer
from pymatgen.core.structure import Structure

try:
    from posym import PointGroup
except ImportError:
    # raise ImportError("posym is not installed. Please install it to use symmetry functions.")
    print("posym is not installed. Please install it to use symmetry functions.")

def get_symmetry_operations(structure: Structure, proper: bool=True) -> np.ndarray:
    """
    Function created by Claude-3.7

    Get all symmetry operations for a given crystal structure.
    
    Args:
        structure: pymatgen Structure object
        
    Returns:
        List of rotation matrices (numpy arrays) from symmetry operations
    """
    analyzer = SpacegroupAnalyzer(structure)
    pg = PointGroup(
        schoenflies_from_hermann(
            analyzer.get_point_group_symbol()
        )
    )

    _symm_ops = [op.matrix_representation for op in pg.all_operations]

    if not proper:
        symm_ops = np.array(_symm_ops)
    else:
        # Remove improper rotations (determinant = -1)
        symm_ops = np.array([op for op in _symm_ops if np.linalg.det(op) > 0])
    
    check_flag = np.allclose(np.einsum('lij,lik->ljk', symm_ops, symm_ops), np.eye(3).reshape(1, 3, 3), atol=1e-5)

    if not check_flag:
        raise Warning("Symmetry operations are not orthogonal.")
    
    return symm_ops

################################################################################################
################################### Taken from doped 2.4.7 #####################################
################################################################################################

# Schoenflies, Hermann-Mauguin, spgid dict: (Taken from the excellent Abipy with GNU GPL License)
_PTG_IDS = [
    ("C1", "1", 1),
    ("Ci", "-1", 2),
    ("C2", "2", 3),
    ("Cs", "m", 6),
    ("C2h", "2/m", 10),
    ("D2", "222", 16),
    ("C2v", "mm2", 25),
    ("D2h", "mmm", 47),
    ("C4", "4", 75),
    ("S4", "-4", 81),
    ("C4h", "4/m", 83),
    ("D4", "422", 89),
    ("C4v", "4mm", 99),
    ("D2d", "-42m", 111),
    ("D4h", "4/mmm", 123),
    ("C3", "3", 143),
    ("C3i", "-3", 147),
    ("D3", "32", 149),
    ("C3v", "3m", 156),
    ("D3d", "-3m", 162),
    ("C6", "6", 168),
    ("C3h", "-6", 174),
    ("C6h", "6/m", 175),
    ("D6", "622", 177),
    ("C6v", "6mm", 183),
    ("D3h", "-6m2", 189),
    ("D6h", "6/mmm", 191),
    ("T", "23", 195),
    ("Th", "m-3", 200),
    ("O", "432", 207),
    ("Td", "-43m", 215),
    ("Oh", "m-3m", 221),
]

_SCH_to_HERM = {t[0]: t[1] for t in _PTG_IDS}
_HERM_to_SCH = {t[1]: t[0] for t in _PTG_IDS}
_SPGID_to_SCH = {t[2]: t[0] for t in _PTG_IDS}
_SCH_to_SPGID = {t[0]: t[2] for t in _PTG_IDS}

sch_symbols = list(_SCH_to_HERM.keys())

def schoenflies_from_hermann(herm_symbol):
    """
    Convert from Hermann-Mauguin to Schoenflies.
    """
    herm_symbol = herm_symbol.replace(".", "")
    schoenflies = _HERM_to_SCH.get(herm_symbol)
    if schoenflies is None:
        # try rearranging, symbols in spglib can be rearranged vs _HERM_to_SCH dict
        # get _HERM_to_SCH key that has the same characters as herm_symbol
        # (i.e. same characters, but possibly in a different order)
        from collections import Counter

        def find_matching_key(input_str, input_dict):
            input_str_counter = Counter(input_str)
            for key in input_dict:
                if Counter(key) == input_str_counter:
                    return key
            return None

        herm_key = find_matching_key(herm_symbol, _HERM_to_SCH)
        if herm_key is not None:
            schoenflies = _HERM_to_SCH[herm_key]

    return schoenflies

################################################################################################
################################### Taken from doped 2.4.7 #####################################
################################################################################################