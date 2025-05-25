import numpy as np

class ROI:
    def __init__(self, x_max, z_max):
        """create a region of interest (ROI) for the diffractometer

        Args:
            x_max (int): N-1 for the N pixels in the x direction
            z_max (int): N-1 for the N pixels in the z direction
        """
        
        self.x_max = x_max
        self.z_max = z_max
        
        self._roi_x_min = int(x_max // 4)
        self._roi_x_max = int(x_max - x_max // 4)
        self._roi_z_min = int(z_max // 4)
        self._roi_z_max = int(z_max - z_max // 4)
        
    @property
    def roi_x_min(self):
        return int(np.floor(
            np.clip(self._roi_x_min, 0, self.x_max)
        ))
    
    @roi_x_min.setter
    def roi_x_min(self, value):
        self._roi_x_min = int(value)
    
    @property
    def roi_x_max(self):
        return int(np.ceil(
            np.clip(self._roi_x_max, self.roi_x_min, self.x_max)
        ))
    @roi_x_max.setter
    def roi_x_max(self, value):
        self._roi_x_max = int(value)
    
    @property
    def roi_z_min(self):
        return int(np.floor(
            np.clip(self._roi_z_min, 0, self.z_max)
        ))
    @roi_z_min.setter
    def roi_z_min(self, value):
        self._roi_z_min = int(value)
    
    @property
    def roi_z_max(self):
        return int(np.ceil(
            np.clip(self._roi_z_max, self.roi_z_min, self.z_max)
        ))
    @roi_z_max.setter
    def roi_z_max(self, value):
        self._roi_z_max = int(value)
        
    def update(self, **kwargs):
        """update the ROI parameters"""
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
            else:
                raise ValueError(f"Invalid parameter {key} for ROI")
            
    def get_current_roi(self):
        """return the current ROI"""
        info = (
            f"Current ROI: \n"
            f"  x_min: {self.roi_x_min:4d}, x_max: {self.roi_x_max:4d}, \n"
            f"  z_min: {self.roi_z_min:4d}, z_max: {self.roi_z_max:4d}"
        )
        return info
    
    def __repr__(self):
        return self.get_current_roi()