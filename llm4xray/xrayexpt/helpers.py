import torch
import numpy as np

def df_to_llm_friendly_format(df, sort_by='intensity', ascending=False, max_rows=100, precision=4):
    """
    Convert a diffraction data DataFrame to an LLM-friendly format,
    properly handling the complex hkl values.
    
    Parameters:
    -----------
    df : pandas.DataFrame
        The DataFrame with diffraction data
    sort_by : str, default='intensity'
        Column to sort by
    ascending : bool, default=False
        Sort in ascending order if True, descending if False
    max_rows : int, default=100
        Maximum number of rows to include
    precision : int, default=4
        Number of decimal places for float values
        
    Returns:
    --------
    str
        LLM-friendly formatted output
    """
    import re
    
    # Create a copy and sort
    df_sorted = df.copy()
    if sort_by in df_sorted.columns:
        df_sorted = df_sorted.sort_values(by=sort_by, ascending=ascending)
    
    # # Limit rows
    # if max_rows and len(df_sorted) > max_rows:
    #     df_display = df_sorted.head(max_rows)
    #     rows_omitted = len(df_sorted) - max_rows
    # else:
    #     df_display = df_sorted
    #     rows_omitted = 0

    df_display = df_sorted
    
    # Start building the output
    output = []
    
    # Add context about the data
    output.append(f"## Diffraction Data Table")
    output.append(f"Table contains {len(df_sorted)} total rows, sorted by `{sort_by}` " +
                 f"in {'ascending' if ascending else 'descending'} order.")
    
    # if rows_omitted > 0:
    #     output.append(f"Note: Showing top {max_rows} rows, {rows_omitted} rows omitted.")
    
    output.append("")  # Empty line
    
    # Define which columns to display in the main table
    main_columns = ['tth', 'intensity', 'd_hkl', 'theta_minus_rel_angle']
    if set(main_columns).issubset(df_display.columns):
        # Generate markdown table header for main data
        output.append("| # | " + " | ".join(main_columns) + " | hkl indices |")
        output.append("|--:|" + "|".join([":----------:" for _ in main_columns]) + "|:----------:|")
        
        # Generate table rows
        for i, (_, row) in enumerate(df_display.iterrows()):
            # Format the basic values
            formatted_values = []
            for col in main_columns:
                value = row[col]
                if isinstance(value, float):
                    formatted_values.append(f"{value:.{precision}f}")
                else:
                    formatted_values.append(str(value))
            
            # Handle hkl values specially
            hkl_value = row.get('hkl', '')
            # # Clean and format hkl value
            hkl_formatted = str(hkl_value).replace("\n", ";")
            # Add row to table
            output.append(f"| {i+1} | " + " | ".join(formatted_values) + f" | {hkl_formatted} |")
    
    # Add summary statistics
    output.append("")  # Empty line
    output.append("### Summary Statistics")
    
    # Summarize numerical columns
    numeric_cols = [col for col in df_sorted.columns if col in ['tth', 'intensity', 'd_hkl']]
    if numeric_cols:
        output.append("#### Key Values")
        
        stats_table = ["| Statistic | " + " | ".join(numeric_cols) + " |",
                       "|:----------|" + "|".join([":----------:" for _ in numeric_cols]) + "|"]
        
        # Add key statistics
        for stat in ['min', 'max', 'mean']:
            if stat == 'min':
                values = [f"{df_sorted[col].min():.{precision}f}" for col in numeric_cols]
            elif stat == 'max':
                values = [f"{df_sorted[col].max():.{precision}f}" for col in numeric_cols]
            elif stat == 'mean':
                values = [f"{df_sorted[col].mean():.{precision}f}" for col in numeric_cols]
            
            stats_table.append(f"| {stat} | " + " | ".join(values) + " |")
        
        output.extend(stats_table)
    
    # Add explanation for the table columns
    output.append("")
    output.append("### Column Descriptions")
    output.append("- **tth**: Two-theta angle (in degrees)")
    output.append("- **intensity**: Relative intensity of the diffraction peak")
    output.append("- **d_hkl**: Interplanar spacing (in Angstroms)")
    output.append("- **hkl indices**: Miller indices representing structural peaks [h k l]")
    
    # Return the complete output as a string
    return "\n".join(output)

def compose_structure_info(structure, precision=4):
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