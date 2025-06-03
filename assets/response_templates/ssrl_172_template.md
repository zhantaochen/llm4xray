# Response Templates

- `ca`: return the information displayed in the terminal. The message should be something like:
    ```
    Calculated Positions:
    H = 2 K = 1 L = 1
    ALPHA = -25.252 BETA = 25.252 AZIMUTH = -90 LAMBDA = 1.54
    Two Theta   Theta      Chi        Phi
    62.9960     31.4980    54.7355    135.0000
    ```
- `wh`: copy and paste the output message of `wh` from the terminal. The message should look something similar to:
    ```
    H K L = -2.99995 0.00000 0.04637    Lambda = 1.60830 Two Theta = 62.59544

        Beta       Psi       Tau       Qaz       Naz
    0.00000 -90.00000  90.00000   0.00000  90.00000

        del       eta       chi       phi        nu        mu
    0.00000   0.00000  90.00000  53.00000  62.59544  31.29772
    ```
- `mv` and `mvr`: copy and paste the output message of `wh` from the terminal. This is to inform the AI agent that the proposed movement is successful or not.
- `pstart`: take a screenshot of the detector image, or copy and paste the saved detector image.
- `dscan`: plot the scan result and pass the plotted figure (screenshot or copy and paste the saved figure).
- `setlat`: Return message like `Lattice constants set to [a] [b] [c] [alpha] [beta] [gamma]`.
- `freeze`: Return message like `Freezing [motor] at [value].`
- `or0`: Return message like `Primary orientation set`.