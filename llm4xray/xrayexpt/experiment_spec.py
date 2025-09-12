import abc
import matplotlib.pyplot as plt
import numpy as np

from pymatgen.core.lattice import Lattice

from llm4xray.xrayexpt.beam import Beam
from llm4xray.xrayexpt.diffractometer import Diffractometer
from llm4xray.xrayexpt.sample import Sample
from llm4xray.xrayexpt.xrd import TorchXRDCalculator, CompositeXRDCalculator
from llm4xray.xrayexpt.image import DetectorImage
from llm4xray.xrayexpt.roi import ROI
from llm4xray.xrayexpt.helpers import df_to_llm_friendly_format, compose_structure_info
from llm4xray.metric.symmetry import get_symmetry_operations
from llm4xray.metric.relative_angle import get_min_relative_angle
from llm4xray.xrayexpt.experiment_spec_utils import FitUtils

from diffcalc.hkl.calc import HklCalculation
from diffcalc.hkl.constraints import Constraints
from diffcalc.hkl.geometry import Position
from diffcalc.ub.calc import UBCalculation

from pprint import pprint
import pandas as pd


class XrayExperimentSPEC:
    
    def __init__(
            self, 
            beam_params: dict=None, 
            diffractometer_params: dict=None, 
            sample_params: dict=None,
            roi_params: dict=None
    ):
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
            'n_phi': (0, 0, 1), # rotation axis
        }
        self._default_sample_params = {
            'structure': None,
            'true_structure': None,
            'orientation': None,
            'size': (1.0, 1.0, 1.0), # mm
        }
        
        self._default_roi_params = {}
        
        self.beam_params = self._default_beam_params.copy()
        if beam_params is not None:
            self.beam_params.update(beam_params)
        
        self.diffractometer_params = self._default_diffractometer_params.copy()
        if diffractometer_params is not None:
            self.diffractometer_params.update(diffractometer_params)
            
        self.sample_params = self._default_sample_params.copy()
        if sample_params is not None:
            self.sample_params.update(sample_params)
            
        self.roi_params = self._default_roi_params.copy()
        if roi_params is not None:
            self.roi_params.update(roi_params)
            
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
            sample_orientation=self.sample.orientation,
            wavelength=self.beam.wavelength,
        )
    
    def _setup_sample(self):
        self.sample = Sample(
            structure=self.sample_params['structure'],
            true_structure=self.sample_params['true_structure'],
            orientation=self.sample_params['orientation'],
            size=self.sample_params['size'],
            multi_grain=self.sample_params.get('multi_grain', None)
        )
        
    def _setup_roi(self):
        self.rois = {}
        for name, params in self.roi_params.items():
            self.rois[name] = ROI(
                detector_size=(self.diffractometer_params['npix_x'], self.diffractometer_params['npix_z']),
                x_range=params.get('x_range', None),
                z_range=params.get('z_range', None),
                name=name,
            )
    
    def _reset_ubcalc(self):
        # set up the ubcalculator from scratch
        self._ubcalc = UBCalculation("sixcircle")
        self._ubcalc.set_lattice(
            name=self.sample.structure.reduced_formula,
            a=self.sample.structure.lattice.a,
            b=self.sample.structure.lattice.b,
            c=self.sample.structure.lattice.c,
            alpha=self.sample.structure.lattice.alpha,
            beta=self.sample.structure.lattice.beta,
            gamma=self.sample.structure.lattice.gamma,
        )
        self._ubcalc.n_phi = self.diffractometer_params['n_phi']

    def setup(self):
        self._setup_beam()
        self._setup_sample()
        self._setup_diffractometer()
        # self._xrd_calc = TorchXRDCalculator(
        #     structure=self.sample.true_structure, wavelength=self.beam.wavelength,
        # )
        self._reset_xrd_calc()
        self._setup_roi()
        self._clear_constraints()
        self._reset_ubcalc()
        self._existing_reflections = []
    
    def _reset_xrd_calc(self):
        """
        Reset the XRD calculator with the current sample structure.
        """
        _xrd_calc = TorchXRDCalculator(
                structure=self.sample.true_structure, wavelength=self.beam.wavelength,
                q_sigma=self.sample_params.get('q_sigma', 0.02),
                anisotropy_factors=self.sample_params.get('anisotropy_factors', None),
                weight=1.0
            )
        self._xrd_calc = _xrd_calc
        if self.sample.multi_grain is not None:
            for grain_id, grain_struct in self.sample.multi_grain_structures.items():
                self._xrd_calc += TorchXRDCalculator(
                    structure=grain_struct, wavelength=self.beam.wavelength,
                    q_sigma=self.sample_params['multi_grain'].get(grain_id, {}).get('q_sigma', 0.02),
                    anisotropy_factors=self.sample_params['multi_grain'].get(grain_id, {}).get('anisotropy_factors', None),
                    weight=self.sample_params['multi_grain'].get(grain_id, {}).get('weight', 1.0)
                )
    
    @property
    def xrd_calc(self):
        """
        Returns the XRD calculator for the sample structure.
        """
        if not hasattr(self, '_xrd_calc'):
            self._reset_xrd_calc()
        return self._xrd_calc
    
    @property
    def motor_pos(self,):
        return Position(
            mu=self.diffractometer.diff_status.mu,
            delta=self.diffractometer.diff_status.delta,
            nu=self.diffractometer.diff_status.nu,
            eta=self.diffractometer.diff_status.eta,
            chi=self.diffractometer.diff_status.chi,
            phi=self.diffractometer.diff_status.phi,
        )

    @property
    def ubcalc(self):
        if not hasattr(self, '_ubcalc'):
            self._reset_ubcalc()
        # make sure the ubcalculator is set up with the current sample structure
        self._ubcalc.set_lattice(
            name=self.sample.structure.reduced_formula,
            a=self.sample.structure.lattice.a,
            b=self.sample.structure.lattice.b,
            c=self.sample.structure.lattice.c,
            alpha=self.sample.structure.lattice.alpha,
            beta=self.sample.structure.lattice.beta,
            gamma=self.sample.structure.lattice.gamma,
        )
        return self._ubcalc
        

    @property
    def hklcalc(self):
        return HklCalculation(
            self.ubcalc,
            constraints=self.constraints,
        )
    
    @property
    def constraints(self):
        return Constraints(self._constraints)

    def update_constraint(self, motor, value):
        """
        Update a specific motor constraint, maintaining max of 3 constraints.
        If motor already exists, it becomes the most recent.
        If motor is new and we're at max capacity, remove oldest constraint.
        """
        # If this motor already has a constraint, remove it from the order list
        # (we'll add it back at the end to mark it as most recent)
        if motor in self._constraints_order:
            self._constraints_order.remove(motor)
        # If we're adding a new constraint and already at max capacity
        elif len(self._constraints) >= 3:
            # Remove the oldest constraint
            oldest_motor = self._constraints_order[0]
            del self._constraints[oldest_motor]
            self._constraints_order.pop(0)
        
        # Add/update the constraint
        self._constraints[motor] = float(value)
        # Add to end of list (most recent)
        self._constraints_order.append(motor)
        
        return self

    def remove_constraint(self, motor):
        """
        Remove a specific motor constraint.
        """
        if motor in self._constraints:
            del self._constraints[motor]
            self._constraints_order.remove(motor)
        
        return self

    def _clear_constraints(self):
        """
        Clear all constraints.
        """
        self._constraints = {}
        self._constraints_order = []
        return self

    def add_reflection(self, hkl: tuple, tag: str, overwrite: bool=False):
        """
        Add the current diffractometer status as a reflection to the ubcalculator.
        
        Args:
            hkl (tuple): the hkl indices of the reflection
            tag (str): the tag of the reflection
            overwrite (bool): whether to overwrite if a reflection with the same tag exists
            
        Returns:
            self
        """
        # Create position object from current diffractometer status
        position = Position(
            mu = self.diffractometer.diff_status.mu,
            delta = self.diffractometer.diff_status.delta,
            nu = self.diffractometer.diff_status.nu,
            eta = self.diffractometer.diff_status.eta,
            chi = self.diffractometer.diff_status.chi,
            phi = self.diffractometer.diff_status.phi,
            indegrees = True
        )
        energy = self.beam.energy

        # Check if a reflection with this tag already exists
        existing_reflections = self._existing_reflections

        added_flag = False
        if tag in existing_reflections:
            if overwrite:
                # Remove the existing reflection first
                self.del_reflection(tag)
                # Now add the new one
                self.ubcalc.add_reflection(
                    hkl=hkl,
                    position=position,
                    energy=energy,
                    tag=tag,
                )
                added_flag = True
            else:
                # If overwrite is not set, just print a message
                # and do not add the reflection
                added_flag = False
                raise ValueError(f"Reflection with tag {tag} already exists. Use overwrite=True to replace it.")
        else:
            # Name doesn't exist yet, add the reflection
            self.ubcalc.add_reflection(
                hkl=hkl,
                position=position,
                energy=energy,
                tag=tag,
            )
            added_flag = True
        
        # If the reflection was added successfully, update the existing reflections list
        if added_flag:
            self._existing_reflections.append(tag)
        else:
            # print(f"Reflection {tag} was not added.")
            raise ValueError(f"Reflection {tag} was not added. It already exists and overwrite is set to False.")
            # If it was not added, we don't need to update the list

        return self
    
    def del_reflection(self, tag: str):
        """
        Delete a reflection from the ubcalculator.
        
        Args:
            tag (str): the tag of the reflection to delete
        Returns:
            self
        """
        # Remove the reflection from the ubcalculator
        try:
            self.ubcalc.del_reflection(tag)
        except ValueError as e:
            print(f"ValueError when deleting reflection in ubcalc: {e}")
        # Remove the tag from the existing reflections list
        if tag in self._existing_reflections:
            self._existing_reflections.remove(tag)
        return self

    def _calc_ub(self, idx1: str, idx2: str):
        """
        Calculate the UB matrix from the current reflections in the ubcalculator.
        Args:
            idx1 (str): the tag of the first reflection
            idx2 (str): the tag of the second reflection
        Returns:
            ub (ndarray): the UB matrix
        """
        self.ubcalc.calc_ub(idx1, idx2)
        return self
    
    def get_ub(self):
        """
        Get the UB matrix from the ubcalculator.
        Returns:
            ub (ndarray): the UB matrix as a 3x3 numpy array
        """
        return np.around(self.ubcalc.UB, decimals=4)
    

    def _ca(self, hkl: tuple, constraints: dict=None):
        """
        Calculate the position of a reflection given its hkl indices and energy.
        Args:
            hkl (tuple): the hkl indices of the reflection
            constraints (dict): the constraints consisted of three angles for the calculation, for example,
                constraints = {
                    "chi": 0.0,
                    "phi": 0.0,
                    "eta": 0.0,
                }
                
        Returns:
            info (str): the calculated angles of the reflection or an error message
        """

        ca_output = {}
        angles = [
            'delta', 'nu', 'mu', 'eta', 'chi', 'phi', 'betain'
        ]
        if constraints is None:
            constraints = {
                "phi"   : 0.0,
                "chi"   : 0.0,
                "eta"   : 0.0,
            }
        constraints = Constraints(constraints)
        # Create a new HklCalculation object
        if self.ubcalc.UB is None:
            info = "UB matrix is not calculated yet. Please calculate it using the calc_ub method first."
        else:
            try:

                for i_pos, (pos, virtual_angles) in enumerate(self.hklcalc.get_position(*hkl, self.beam.wavelength)):
                
                    _key = f'option_{i_pos}'
                    _ang = [pos.delta, pos.nu, pos.mu, pos.eta, pos.chi, pos.phi, virtual_angles['betain']]
                    _ang = [np.round(a, 4) for a in _ang]
                    ca_output[_key] = _ang

                df = pd.DataFrame(ca_output, index=angles)
                info = df.T.to_string(col_space=10)
            except Exception as e:
                info = f"Error in calculation: {e}"
        return info
    
    def print_ubcalc_info(self):
        return self.ubcalc.__str__()

    def _mv(self, **kwargs):
        self.diffractometer.update_diff_status(**kwargs)
        # return self.diffractometer.get_current_diffractometer_status()
        return self.wm()

    def _get_detector_image(self, exposure_time: float=1.0):
        q_vectors_sample = self.diffractometer.cur_q_vectors_sample
        intensity = self._xrd_calc(q_vectors_sample)
        image = DetectorImage(
            intensity=intensity.detach().cpu().numpy(),
            q_vectors=q_vectors_sample.detach().cpu().numpy(),
            beam_stop=self.diffractometer.beam_stop_mask.detach().cpu().numpy(),
            exposure_time=exposure_time,
            effects='all'
        )
        return image
        
    def _meas(self, exposure_time: float=1.0):
        """
        Measure the sample and return the detector image.
        Args:
            exposure_time (float): exposure time in seconds
        Returns:
            image (ndarray): the measured image
        """
        q_vectors_sample = self.diffractometer.cur_q_vectors_sample
        intensity = self._xrd_calc(q_vectors_sample)
        image = DetectorImage(
            intensity=intensity.detach().cpu().numpy(),
            q_vectors=q_vectors_sample.detach().cpu().numpy(),
            beam_stop=self.diffractometer.beam_stop_mask.detach().cpu().numpy(),
            exposure_time=exposure_time,
            effects='all'
        ).apply_effects()
        return image.get_image()
    
    def _get_hkl(self,):
        """
        Calculate the hkl indices of the current diffractometer status.

        Returns:
            hkl (tuple): the hkl indices of the reflection
        """
        hkl = self.hklcalc.get_hkl(self.motor_pos, self.beam.wavelength)
        return hkl
    
    def _get_virtual_angles(self,):
        return self.hklcalc.get_virtual_angles(self.motor_pos)
    
    def dscan(self, motor, start, finish, intervals, time, roi_name, fit=None):
        """
        Perform a scan on the specified parameter.
        
        Args:
            motor (str): the parameter to scan
            start (float): the minimum value of the parameter
            finish (float): the maximum value of the parameter
            intervals (int): the number of points to scan
            time (float): exposure time for each point
            roi_name (str): the name of the ROI to use for the scan
            fit (str, optional): type of fit to apply to the scan results, e.g., 'gaussian', 'lorentzian', 'tophat'
            
        Returns:
            dict: A dictionary containing self, success status, message, and optional plot image
        """
        output = {}    
        last_scan = None    # Also initialize last_scan to be safe
        try:
            
            if roi_name is None:
                roi_name = list(self.rois.keys())[0]
            _roi = self.rois[roi_name]
            scan_results = {roi_name: []}
            original_param_value = getattr(self.diffractometer.diff_status, motor)
            scan_params = np.linspace(float(start) + original_param_value, 
                                      float(finish) + original_param_value, 
                                      int(intervals)).astype('float').tolist()
            for param_value in scan_params:
                self._mv(**{motor: param_value})
                image = self._meas(exposure_time=time)
                value = image.T[_roi.roi_x_min:_roi.roi_x_max,
                                _roi.roi_z_min:_roi.roi_z_max].sum()
                scan_results[roi_name].append(float(value))
            self._mv(**{motor: original_param_value})  # Reset the motor to its original position
            # Store scan results
            last_scan = {
                'param_name': motor,
                'scan_params': scan_params,
                'scan_results': scan_results,
            }
            message = f"Scan completed successfully. {len(scan_params)} points scanned."

            if fit is not None:
                try:
                    last_scan['fit_params'] = {}
                    last_scan['fit_type'] = fit
                    curve_fitter = FitUtils(min_snr=2.0)
                    for roi_name, intensity_value in scan_results.items():
                        _fit_params = curve_fitter.fit_curve(x=scan_params, 
                                                             y=intensity_value, 
                                                             curve_type=fit)
                        last_scan['fit_params'][roi_name] = _fit_params
                        message += f"\nFit parameters for {roi_name}: {_fit_params}"
                except Exception as e:
                    message += f"\nError fitting curve: {str(e)}"
                    last_scan['fit_params'] = None
                    
            # Store the scan results in the object for later use
            self.last_scan = last_scan

            success = True
        except Exception as e:
            message = f"Error during scan: {str(e)}"
            success = False
        # output["object"] = self
        output["success"] = success
        output["message"] = message
        output["scan_details"] = last_scan if success else None
        return output
    
    def get_sample_information(self, **kwargs):
        """
        Get basic sample structure and peak information.
        
        Parameters:
        -----------
        sort_by : str, default='none'
            Column to sort by. Common options are 'intensity' or 'tth'.
        ascending : bool, default=False
            Sort in ascending order if True, descending if False.
        max_rows : int, optional
            Maximum number of rows to include in the markdown table.
        precision : int, optional
            Maximum precision for float values.
            
        Returns:
        --------
        str
            Markdown formatted string with available structure and peak information.
        """
        sample_info = compose_structure_info(self.sample.structure, precision=4)
        peak_info = self.list_peaks(**kwargs)
        # Combine them with proper section headers
        combined_info = "# XRD Analysis Results\n\n"
        
        combined_info += f"Incident X-ray wavelength: {self.beam.wavelength:.4f} Angstrom\n"
        
        # Add sample structure section
        combined_info += "## Sample Structure Information\n"
        combined_info += "```\n" + sample_info + "\n```\n\n"
        
        # Add divider
        combined_info += "---\n\n"
        
        # Add peaks section
        combined_info += "## Diffraction Peak Analysis\n\n"
        combined_info += peak_info
        
        # Add footer with usage hints
        combined_info += "\n\n---\n"
        combined_info += "_Note: This data combines the crystal structure parameters with calculated diffraction peaks. " 
        combined_info += "The 'tth' values represent the two-theta angles where diffraction peaks occur, while 'intensity' " 
        combined_info += "indicates the relative strength of each peak._"
        
        return combined_info
    
    def list_peaks_deprecated(self, sort_by='intensity', ascending=False, max_rows=100, precision=4, include_rel_angle=True):
        """
        Convert a pandas DataFrame of available peaks to a markdown table string, with sorting options.
        
        Parameters:
        -----------
        sort_by : str, default='none'
            Column to sort by. Common options are 'intensity' or 'tth'.
        ascending : bool, default=False
            Sort in ascending order if True, descending if False.
        max_rows : int, optional
            Maximum number of rows to include in the markdown table.
        precision : int, optional
            Maximum precision for float values.
            
        Returns:
        --------
        str
            Markdown formatted table string with available structural peak information.
        """
        
        if not include_rel_angle:
            df = self.xrd_calc.xrd_peaks.copy()
        else:
            def calculate_theta_rel_angle(row):
                hkl = row.hkl[0]
                # loop over all hkl indices in the row
                # reject anything that gives negative theta-rel_angle
                # reject anything that violates the limit of eta
                rel_angle = self.calculate_relative_angle(hkl, self.diffractometer_params['n_phi'])
                theta = row.tth/2
                return theta - rel_angle
            df = self.xrd_calc.xrd_peaks.copy()
            df['theta_minus_rel_angle'] = df.apply(calculate_theta_rel_angle, axis=1)

        peak_info = df_to_llm_friendly_format(
            df,
            sort_by=sort_by,
            ascending=ascending,
            max_rows=max_rows,
            precision=precision,
        )

        return peak_info


    def list_peaks(self, sort_by='intensity', ascending=False, max_rows=100, precision=4):
        """
        Convert a pandas DataFrame of available peaks to a markdown table string, with sorting options.
        
        Parameters:
        -----------
        sort_by : str, default='none'
            Column to sort by. Common options are 'intensity' or 'tth'.
        ascending : bool, default=False
            Sort in ascending order if True, descending if False.
        max_rows : int, optional
            Maximum number of rows to include in the markdown table.
        precision : int, optional
            Maximum precision for float values.
            
        Returns:
        --------
        str
            Markdown formatted table string with available structural peak information.
        """
        df = self.xrd_calc.xrd_peaks.copy()
        
        extended_rows = []
        idx_name = 0
        group_id = 0  # This will be our "equivalence group" identifier

        for idx, row_df in self.xrd_calc.xrd_peaks.iterrows():
            group_members_added = False  # Flag to track if any group members were added
            
            for _hkl in row_df.hkl:
                rel_angle = self.calculate_relative_angle(_hkl, self.diffractometer_params['n_phi'])
                theta_minus_rel_angle = row_df.tth/2 - rel_angle
                if theta_minus_rel_angle < 0:
                    continue
                    
                # If we get here, we're adding a peak
                extended_row = row_df.copy().drop('hkl')
                extended_row['hkl'] = _hkl
                extended_row['equivalent_group'] = group_id  # Add the group identifier
                extended_row['theta_minus_rel_angle'] = theta_minus_rel_angle
                extended_row.name = idx_name
                extended_rows.append(extended_row)
                idx_name += 1
                group_members_added = True  # Set flag that we added at least one member
            
            # Only increment group_id if at least one member was added
            if group_members_added:
                group_id += 1

        # Create DataFrame
        df_extended = pd.DataFrame(extended_rows)

        peak_info = df_to_llm_friendly_format(
            df_extended,
            sort_by=sort_by,
            ascending=ascending,
            max_rows=max_rows,
            precision=precision,
        )

        return peak_info
    
    def calculate_relative_angle(self, hkl, surface_normal=(0,0,1)):
        """
        Calculate the angle (chi) between a reciprocal lattice vector and a surface normal
        
        Parameters:
        -----------
        recip_lattice : pymatgen.core.lattice.Lattice
            The reciprocal lattice object
        hkl : tuple or list
            Miller indices (H,K,L) of the target peak
        surface_normal : tuple or list
            Miller indices of the surface normal direction (default: [0,0,1])
            
        Returns:
        --------
        float
            The angle in degrees between the two directions
        """
        # Convert Miller indices to cartesian coordinates in reciprocal space
        recip_lattice = self.sample.structure.lattice.reciprocal_lattice
        hkl_cart = recip_lattice.get_cartesian_coords(hkl)
        surface_cart = recip_lattice.get_cartesian_coords(surface_normal)
        # print(hkl_cart, surface_cart)
        # Calculate the angle between the vectors
        dot_product = np.dot(hkl_cart, surface_cart)
        hkl_magnitude = np.linalg.norm(hkl_cart)
        surface_magnitude = np.linalg.norm(surface_cart)
        
        # Calculate cosine of the angle
        cos_angle = dot_product / (hkl_magnitude * surface_magnitude)
        
        # Handle numerical precision issues
        cos_angle = max(min(cos_angle, 1.0), -1.0)
        
        # Calculate the angle in degrees
        angle_rad = np.arccos(cos_angle)
        angle_deg = np.degrees(angle_rad)
        
        return angle_deg

    def evaluate_alignment_error(self,):
        """
        Evaluate the alignment of the sample by calculating the minimum relative angle
        """
        R_pred = self.ubcalc.U
        R_target = self.sample.orientation_diffcalc
        symm_ops = get_symmetry_operations(self.sample.true_structure)
        ang = get_min_relative_angle(
            R_pred, R_target, symm_ops
        )
        return f"Relative angle from the truth is {ang} degrees."
    
    def evaluate_lattice_error(self,):
        """
        Evaluate the error in the lattice parameters by comparing the current sample structure
        with the true structure.
        
        Returns:
            str: A message indicating the error in lattice parameters.
        """
        if self.sample.true_structure is None:
            return "True structure is not defined. Cannot evaluate lattice error."
        
        current_lattice = self.sample.structure.lattice
        true_lattice = self.sample.true_structure.lattice
        
        # Calculate relative errors in lattice parameters
        a_error = current_lattice.a - true_lattice.a
        b_error = current_lattice.b - true_lattice.b
        c_error = current_lattice.c - true_lattice.c

        return f"Lattice parameter errors: a: {a_error:f} Å, b: {b_error:f} Å, c: {c_error:f} Å"
    
    def reveal_true_offsets(self,):
        message = (
            f"True offsets for the sample structure are:\n"
            f"  chi: {self.diffractometer.diff_status.chi_diff:f} degrees\n"
            f"  phi: {self.diffractometer.diff_status.phi_diff:f} degrees\n"
            f"  del: {self.diffractometer.diff_status.delta_diff:f} degrees\n"
            f"  eta: {self.diffractometer.diff_status.eta_diff:f} degrees\n"
            f"  nu : {self.diffractometer.diff_status.nu_diff:f} degrees\n"
            f"  mu : {self.diffractometer.diff_status.mu_diff:f} degrees\n"
        )
        return message

    def setlat(self, a, b, c, alpha, beta, gamma):
        """
        Update lattice parameters selectively, keeping existing values for any unspecified parameters.
        
        Args:
            a, b, c: Lattice lengths in Angstroms
            alpha, beta, gamma: Lattice angles in degrees

        Returns:
            dict: A dictionary containing self, success status, and message
        """

        try:
            # Get current lattice parameters
            current_abc = self.sample.structure.lattice.abc
            current_angles = self.sample.structure.lattice.angles
            
            # Create new parameters list, using current values for any None inputs
            new_params = [
                a if a is not None else current_abc[0],
                b if b is not None else current_abc[1],
                c if c is not None else current_abc[2],
                alpha if alpha is not None else current_angles[0],
                beta if beta is not None else current_angles[1],
                gamma if gamma is not None else current_angles[2]
            ]
            
            # Create and apply new lattice
            self.sample.structure.lattice = Lattice.from_parameters(*new_params)
            output = {
                "success": True,
                "message": f"Lattice parameters updated to: {new_params}"
            }
        except Exception as e:
            output = {
                "success": False,
                "message": f"Error updating lattice parameters: {str(e)}"
            }
        # output["object"] = self

        return output


    def or0(self, H, K, L):
        """
        Set the orientation of the sample in the diffractometer.
        
        Args:
            H (float): the H index of the reflection
            K (float): the K index of the reflection
            L (float): the L index of the reflection
            
        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            output = {
                "message": ""
            }
            self.add_reflection((H, K, L), tag='reflection_0', overwrite=True)
            output["message"] += f"Reflection 0 added with indices: {H}, {K}, {L}\n"
            if 'reflection_1' in self._existing_reflections:
                self._calc_ub('reflection_0', 'reflection_1')
                output["message"] += "UB matrix calculated.\n"
            else:
                output["message"] += "Reflection 1 not found. UB matrix not calculated.\n"
            output["success"] = True
        except Exception as e:
            output = {
                "success": False,
                "message": f"Error setting orientation: {str(e)}"
            }
        # output["object"] = self
        return output
    
    def or1(self, H, K, L):
        """
        Set the orientation of the sample in the diffractometer.
        
        Args:
            H (float): the H index of the reflection
            K (float): the K index of the reflection
            L (float): the L index of the reflection

        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            output = {
                "message": ""
            }
            self.add_reflection((H, K, L), tag='reflection_1', overwrite=True)
            output["message"] += f"Reflection 1 added with indices: {H}, {K}, {L}\n"
            if 'reflection_0' in self._existing_reflections:
                self._calc_ub('reflection_0', 'reflection_1')
                output["message"] += "UB matrix calculated.\n"
            else:
                output["message"] += "Reflection 0 not found. UB matrix not calculated.\n"
            output["success"] = True
        except Exception as e:
            output = {
                "success": False,
                "message": f"Error setting orientation: {str(e)}"
            }
        # output["object"] = self
        return output

    def ca(self, H, K, L):
        """
        Calculate the position of a reflection given its hkl indices and energy.
        Args:
            H (float): the H index of the reflection
            K (float): the K index of the reflection
            L (float): the L index of the reflection
            constraints (dict): the constraints consisted of three angles for the calculation, for example,
                constraints = {
                    "chi": 0.0,
                    "phi": 0.0,
                    "eta": 0.0,
                }
                
        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            output = {
                "message": ""
            }
            info = self._ca(hkl=(H, K, L), constraints=self._constraints)
            output["message"] += f"Calculated angles for reflection ({H}, {K}, {L}):\n{info}\n"
            output["success"] = True
        except Exception as e:
            output = {
                "success": False,
                "message": f"Error in calculation: {str(e)}"
            }
        # output["object"] = self
        return output

    def freeze(self, motor, value):
        """
        Freeze the specified motor to the given value.
        
        Args:
            motor (str): the name of the motor to freeze
            value (float): the value to freeze the motor to

        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            self.update_constraint(motor, value)
            message = f"Motor {motor} frozen at {value}"
            success = True
        except Exception as e:
            message = f"Error freezing motor {motor} at {value}: {str(e)}"
            success = False
        output = {
            # "object": self,            # The updated experiment object
            "success": success,     # Whether the operation was successful 
            "message": message,
        }
        return output

    def unfreeze(self, motor):
        """
        Unfreeze the specified motor to the given value.
        
        Args:
            motor (str): the name of the motor to freeze

        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            self.remove_constraint(motor)
            message = f"Motor {motor} unfrozen"
            success = True
        except Exception as e:
            message = f"Error unfreezing motor {motor}: {str(e)}"
            success = False
        output = {
            # "object": self,            # The updated experiment object
            "success": success,     # Whether the operation was successful 
            "message": message,
        }
        return output
    
    def umv(self, **kwargs):
        """
        Move the specified motor to the given value.
        
        Args:
            motor (str): the name of the motor to move
            value (float): the value to move the motor to
            
        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            message = self._mv(**kwargs)
            success = True
        except Exception as e:
            message = f"Error moving motors: {str(e)}"
            success = False
        
        output = {
            # "object": self,            # The updated experiment object
            "success": success,     # Whether the operation was successful 
            "message": message,
        }
        return output
    
    def mvr(self, motor, value):
        """
        Move the specified motor by the given value.
        
        Args:
            motor (str): the name of the motor to move
            value (float): the value to move the motor by
            
        Returns:
            dict: A dictionary containing self, success status, and message
        """
        try:
            message = self._mv(**{motor: self.diffractometer.diff_status[motor] + float(value)})
            success = True
        except Exception as e:
            message = f"Error moving motor {motor} by {value}: {str(e)}"
            success = False
        output = {
            # "object": self,            # The updated experiment object
            "success": success,     # Whether the operation was successful 
            "message": message,
        }
        return output
    
    def pd_exposure(self, time, colormap='viridis'):
        """
        Collect detector image for an exposure time of [time] seconds and return
        an object that can be visualized by LLM.

        Args:
            time (float): the exposure time in seconds
            save_path (str, optional): Path to save the image. If None, the image is not saved.
            colormap (str): Matplotlib colormap to use for the image display
        
        Returns:
            image: Image object or raw image data
        """

        try:
            # Get the raw detector image
            raw_image = self._meas(exposure_time=time)
            
            # Create a response dictionary
            response = {
                "success": True,
                "image": raw_image,
                "message": f"Detector image collected with exposure time: {time}s.",
                # "object": None
            }
        except Exception as e:
            # Handle any exceptions that occur during measurement
            response = {
                "success": False,
                "message": f"Error collecting detector image: {str(e)}",
                "image": None,
                # "object": None
            }

        return response
    
    def wh(self):
        """ 
        Print the current status of the diffractometer

        Returns:
            dict: A dictionary containing self, success status, and message
        
        """    
        # Format output string

        if self.ubcalc.UB is not None:
            H, K, L = self._get_hkl()
            virtual_angles = self._get_virtual_angles()
            two_theta = virtual_angles['ttheta']
            alpha = virtual_angles['alpha']
            beta = virtual_angles['beta']
            psi = virtual_angles['psi']
            tau = virtual_angles['tau']
            qaz = virtual_angles['qaz']
            naz = virtual_angles['naz']
        else:
            H, K, L = np.nan, np.nan, np.nan
            two_theta = np.nan
            alpha = np.nan
            beta = np.nan
            psi = np.nan
            tau = np.nan
            qaz = np.nan
            naz = np.nan
        
        headers_dict = {
            'Beta': beta,
            'Psi': psi,
            'Tau': tau,
            'Qaz': qaz,
            'Naz': naz,
        }
        lower_motors = ['delta', 'eta', 'chi', 'phi', 'nu', 'mu']

        message = f"\nH K L = {H:.5f} {K:.5f} {L:.5f}"
        message += f"    Lambda = {self.beam.wavelength:.5f} Two Theta = {two_theta:.5f}\n\n"
        
        # Add motor position headers and values
        motor_line = " ".join(f"{headers_dict[motor]:>9.5f}" for motor in headers_dict.keys())
        message += f"{'Beta':>9} {'Psi':>9} {'Tau':>9} {'Qaz':>9} {'Naz':>9}\n"
        message += motor_line + "\n\n"
        
        # Add lowercase motor headers and values
        lower_line = " ".join(f"{getattr(self.diffractometer.diff_status, motor):>9.5f}" for motor in lower_motors)
        message += f"{'del':>9} {'eta':>9} {'chi':>9} {'phi':>9} {'nu':>9} {'mu':>9}\n"
        message += lower_line
        
        output = {
            # "object": self,            # The updated experiment object
            "success": True,     # Whether the operation was successful 
            "message": message,
        }

        return output
    
    def ubr(self, H, K, L):
        """
        Move motors to the calculated position of the reflection (H, K, L).

        Args:
            H (float): the H index of the reflection
            K (float): the K index of the reflection
            L (float): the L index of the reflection
            
        Returns:
            dict: A dictionary containing self, success status, and message
        """
        result = {
            # "object": self,
            "success": False,
            "message": "",
            "details": {}
        }
        
        try:
            # Get all possible solutions for the given HKL
            solutions = self.hklcalc.get_position(H, K, L, self.beam.wavelength)
            
            if not solutions:
                result["message"] = f"No solutions found for HKL({H}, {K}, {L})"
                return result
            
            # Check if we have motor limits defined
            has_limits = hasattr(self, 'motor_limits') and isinstance(self.motor_limits, dict)
            
            # Try each solution until we find one that works
            for i, solution in enumerate(solutions):
                positions, pseudo_angles = solution
                
                # Check if this solution fits within motor limits (if they exist)
                valid_solution = True
                limit_violations = []
                
                if has_limits:
                    for motor_name, limit in self.motor_limits.items():
                        if hasattr(positions, motor_name):
                            motor_value = getattr(positions, motor_name)
                            min_val, max_val = limit
                            
                            if motor_value < min_val or motor_value > max_val:
                                valid_solution = False
                                limit_violations.append(f"{motor_name} = {motor_value:.4f} is outside limits [{min_val}, {max_val}]")
                
                if valid_solution:
                    # Found a valid solution, move motors to these positions
                    # Get the motor names from the positions object
                    motor_names = [attr for attr in dir(positions) 
                                if not attr.startswith('_') and not callable(getattr(positions, attr))]
                    
                    result["message"] = f"Successfully moved to HKL({H}, {K}, {L}) using solution {i+1}"
                    result["success"] = True
                    result["details"]["solution_number"] = i+1
                    result["details"]["motor_positions"] = {}
                    
                    # Update motor positions
                    for motor in motor_names:
                        value = getattr(positions, motor)
                        # Only update meaningful motors (e.g., skip non-physical values)
                        if isinstance(value, (int, float)) and not isinstance(value, bool):
                            result["details"]["motor_positions"][motor] = value
                            # Use existing umv method to actually move the motor
                            self._mv({motor: value})
                    
                    # Include pseudo angles in the result
                    if pseudo_angles:
                        result["details"]["pseudo_angles"] = pseudo_angles
                    
                    return result
                
                # If this is the first solution and it's valid, don't try others
                if i == 0 and valid_solution:
                    break
            
            # If we get here, no solutions worked
            result["message"] = f"None of the {len(solutions)} solutions for HKL({H}, {K}, {L}) fit within motor limits. Motor positions unchanged."
            result["details"]["attempted_solutions"] = len(solutions)
            
            if limit_violations:
                result["details"]["last_solution_violations"] = limit_violations
            
            return result
        
        except Exception as e:
            result["message"] = f"Error moving to HKL({H}, {K}, {L}): {str(e)}"
            result["details"]["error"] = str(e)
            return result
        
        
    def wm(self):
        """
        Return a string displaying the current motor positions and ranges.
        Shows the current motor positions along with their high and low limits.
        
        Returns:
            str: Formatted string showing motor positions and ranges
        """
        # Define the motors to display
        motors = ['del', 'eta', 'chi', 'phi', 'nu', 'mu']
        
        # Initialize the result string
        result = []
        
        # First row - motor names
        header = "                 "
        for motor in motors:
            header += f"{motor:>12}"
        result.append(header)
        
        # Current positions and ranges
        rows = ["User", " High", " Current", " Low"]
        values = [
            [
            self.diffractometer.diff_status.delta_range[1], self.diffractometer.diff_status.eta_range[1], self.diffractometer.diff_status.chi_range[1], 
            self.diffractometer.diff_status.phi_range[1], self.diffractometer.diff_status.nu_range[1], self.diffractometer.diff_status.mu_range[1]],
            [
            self.diffractometer.diff_status.delta, self.diffractometer.diff_status.eta, self.diffractometer.diff_status.chi, 
            self.diffractometer.diff_status.phi, self.diffractometer.diff_status.nu, self.diffractometer.diff_status.mu],
            [
            self.diffractometer.diff_status.delta_range[0], self.diffractometer.diff_status.eta_range[0], self.diffractometer.diff_status.chi_range[0], 
            self.diffractometer.diff_status.phi_range[0], self.diffractometer.diff_status.nu_range[0], self.diffractometer.diff_status.mu_range[0]]
        ]
        
        # Build each row as a string
        for i, row_name in enumerate(rows):
            # For the "User" row, just add the label
            if row_name == "User":
                result.append(f"{row_name}")
                continue
                
            # For other rows, build the values string
            row_str = f"{row_name:<18}"
            for j, motor in enumerate(motors):
                value = values[i-1][j]  # Adjust index since we skipped User row in values
                # Format floating point numbers with appropriate precision
                if isinstance(value, float):
                    row_str += f"{float(value):>11.5f} "
                else:
                    row_str += f"{value:^10}"
            result.append(row_str)
        
        # Add empty line at the end for better readability
        result.append("")
        
        # Join all lines into a single string and return
        return "\n".join(result)