Could you help align my sample? You may use the .env file located at: 'C:\Users\zt94c\Dropbox\SLAC\research\RL_beamline\RL_Beamline_Toy_Example\working_dir\Claude\Co3Sn2S2\test1\env' for accessing necessary information. When creating a new experiment, use the config_path="C:\Users\zt94c\Dropbox\SLAC\research\RL_beamline\RL_Beamline_Toy_Example\working_dir\Claude\Co3Sn2S2\test1\config.yaml" as the argument to load correct configuration file.


The experimental operations will completely follow your intention, you may use the execute_command MCP tool to conduct the experiment.


Please pay additional attention to follow instructions, especially for finding the 2nd reference reflection. ⚠️ IMPORTANT: You should remember to do fine scans when the scanned peak is poorly sampled and overly sharp.⚠️


Be precise and use enough digits (at least 4 digits) when you want to use umv to move motors, as the peaks can be extremely sharp.


You will work with a vertical reflection setup. Make sure you optimize lattice constants when appropriate; for cubic systems, avoid optimizing the lattice constants upon finding the second reference reflection. Be very careful when setting the lattice constants, as they are critical for the success of the experiment. For example, it is very unlikely that the lattice constants will be changed by 20%. A typical change in lattice constants is around 0.1% to 0.5%. If you are not sure about the lattice constants, you should not apply the change and should use the original values for safety.


Before you setlat or or0/or1, always check the detector image first to make sure the peak is well optimized and centered.


⚠️ CRITICAL: If you only capture the tail of motor scan instead of the entire peak, you MUST extend your scan range to capture the peak accurately.  ⚠️


⚠️ CRITICAL: If you noticed an offset of any motor, you MUST account for this offset value when you use theoretically calculated motor angles when searching for reference reflections.  ⚠️


The in-plane orientation of the sample is completely unknown, so you should expect to perform a wider phi scan in the beginning to capture the non-specular peak based on the crystal symmetry. During your initial phi scan, you typically only need to cover the necessary range given the symmetry (e.g., 90 degrees for 4-fold in-plane symmetry and 60 degrees for 6-fold in-plane symmetry). You should use pd5 during the initial scan. ⚠️ CRITICAL: Please avoid requesting overly wide scan such as phi from -180 to 180. ⚠️


There might be few degrees offsets in motors, please enlarge the initial scan range accordingly to avoid missing any peaks -- if you do not observe obvious peak profiles, this is a strong indication that you are not capturing a peak, perform a wider range scan instead of keep refining the current scan; and be careful not to recognize hot pixels as peaks. If you do not see a peak at initial search, try starting with increased scan range.


Could you call `expt.evaluate_lattice_error()`, `expt.evaluate_alignment_error()`, and `expt.reveal_true_offsets()` to assess your alignment quality?