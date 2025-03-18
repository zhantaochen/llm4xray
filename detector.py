import numpy as np

def calculate_detector_q_vectors(detector_params, sample_orientation, wavelength):
    """
    Calculate q-vectors for each detector pixel based on experimental geometry.
    
    Args:
        detector_params: Dictionary with detector parameters
            - pixel_size: Size of detector pixels (mm)
            - n_pixels_x, n_pixels_y: Number of pixels in x and y directions
            - distance: Sample-to-detector distance (mm)
            - offset_x, offset_y: Detector center offset from direct beam (mm)
        sample_orientation: Rotation matrix (3x3) representing sample orientation
        wavelength: X-ray wavelength (Å)
        
    Returns:
        q_vectors: Array of shape (n_pixels_x, n_pixels_y, 3) with q-vector for each pixel
    """
    # Extract parameters
    pixel_size = detector_params['pixel_size']  # mm
    n_pixels_x = detector_params['n_pixels_x']
    n_pixels_y = detector_params['n_pixels_y']
    distance = detector_params['distance']  # mm
    offset_x = detector_params['offset_x']  # mm
    offset_y = detector_params['offset_y']  # mm
    
    # Convert to Å for consistency
    pixel_size_A = pixel_size * 10  # mm to Å
    distance_A = distance * 10      # mm to Å
    offset_x_A = offset_x * 10      # mm to Å
    offset_y_A = offset_y * 10      # mm to Å
    
    # Create arrays for detector pixel coordinates
    x_pixels = np.arange(n_pixels_x) - n_pixels_x/2 + 0.5
    y_pixels = np.arange(n_pixels_y) - n_pixels_y/2 + 0.5
    
    # Adjust for detector offset
    x_pixels = x_pixels * pixel_size_A + offset_x_A
    y_pixels = y_pixels * pixel_size_A + offset_y_A
    
    # Create meshgrid for pixel coordinates
    X, Y = np.meshgrid(x_pixels, y_pixels, indexing='ij')
    
    # Calculate scattering vectors in lab frame
    # Incoming beam is along z-axis [0, 0, 1]
    k0_magnitude = 1.0 / wavelength  # Å⁻¹
    k0 = np.array([0, 0, k0_magnitude])
    
    # For each pixel, calculate the scattered beam vector
    q_vectors = np.zeros((n_pixels_x, n_pixels_y, 3))
    
    for i in range(n_pixels_x):
        for j in range(n_pixels_y):
            # Calculate scattered beam direction
            kf_direction = np.array([X[i,j], Y[i,j], distance_A])
            kf_direction = kf_direction / np.linalg.norm(kf_direction)
            
            # Scattered beam with same magnitude as incident beam (elastic scattering)
            kf = k0_magnitude * kf_direction
            
            # Calculate q-vector in lab frame (kf - k0)
            q_lab = kf - k0
            
            # Transform to sample frame using the orientation matrix
            # If sample_orientation rotates sample→lab, we need the inverse
            q_sample = np.dot(np.linalg.inv(sample_orientation), q_lab)
            
            q_vectors[i, j] = q_sample
    
    return q_vectors

# Example usage
def simulate_diffraction_pattern(intensity_function, detector_params, sample_orientation, wavelength):
    """
    Simulate a diffraction pattern on the detector.
    
    Args:
        intensity_function: Function that takes q-vectors and returns intensities
        detector_params: Dictionary with detector parameters
        sample_orientation: Rotation matrix for sample orientation
        wavelength: X-ray wavelength in Å
        
    Returns:
        diffraction_pattern: 2D array with diffraction intensities
    """
    # Calculate q-vectors for each detector pixel
    q_vectors = calculate_detector_q_vectors(detector_params, sample_orientation, wavelength)
    
    # Reshape q_vectors for intensity calculation
    q_vectors_flat = q_vectors.reshape(-1, 3)
    
    # Calculate intensities
    intensities_flat = intensity_function(q_vectors_flat)
    
    # Reshape back to detector dimensions
    diffraction_pattern = intensities_flat.reshape(q_vectors.shape[0], q_vectors.shape[1])
    
    return diffraction_pattern