import numpy as np

class ROI:
    def __init__(self, detector_size, x_range=None, z_range=None, name=None):
        """create a region of interest (ROI) for the diffractometer

        Args:
            x_max (int): N-1 for the N pixels in the x direction
            z_max (int): N-1 for the N pixels in the z direction
        """
        
        self.det_x_max, self.det_z_max = detector_size
        
        if x_range is not None:
            self._roi_x_min, self._roi_x_max = x_range
        else:
            self._roi_x_min = int(self.det_x_max // 4)
            self._roi_x_max = int(self.det_x_max - self.det_x_max // 4)
            
        if z_range is not None:
            self._roi_z_min, self._roi_z_max = z_range
        else:
            self._roi_z_min = int(self.det_z_max // 4)
            self._roi_z_max = int(self.det_z_max - self.det_z_max // 4)
        
        if name is None:
            self.name = f"ROI_xmin{self._roi_x_min}_xmax{self._roi_x_max}_zm{self._roi_z_min}_zmax{self._roi_z_max}"
        else:
            self.name = name
        
    @property
    def roi_x_min(self):
        return int(np.floor(
            np.clip(self._roi_x_min, 0, self.det_x_max)
        ))
    
    @roi_x_min.setter
    def roi_x_min(self, value):
        self._roi_x_min = int(value)
    
    @property
    def roi_x_max(self):
        return int(np.ceil(
            np.clip(self._roi_x_max, self.roi_x_min, self.det_x_max)
        ))
    @roi_x_max.setter
    def roi_x_max(self, value):
        self._roi_x_max = int(value)
    
    @property
    def roi_z_min(self):
        return int(np.floor(
            np.clip(self._roi_z_min, 0, self.det_z_max)
        ))
    @roi_z_min.setter
    def roi_z_min(self, value):
        self._roi_z_min = int(value)
    
    @property
    def roi_z_max(self):
        return int(np.ceil(
            np.clip(self._roi_z_max, self.roi_z_min, self.det_z_max)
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