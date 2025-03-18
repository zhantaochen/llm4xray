import plotly.graph_objects as go
import matplotlib.pyplot as plt
import numpy as np

def normalize(data):
    return (data - data.min()) / (data.max() - data.min())

def visualize_detector_position(pos_3d, detector_center_pos, detector_orientation):
    # Assuming qmap is the NxNx3 numpy array
    N = pos_3d.shape[0]

    # Extract x, y, z coordinates
    x = pos_3d[..., 0].flatten()
    y = pos_3d[..., 1].flatten()
    z = pos_3d[..., 2].flatten()

    # Create a 3D scatter plot
    fig = go.Figure(data=[go.Scatter3d(
        x=x,
        y=y,
        z=z,
        mode='markers',
        marker=dict(
            size=1,
            color=normalize(np.linalg.norm(pos_3d, axis=-1)).flatten(),  # Set color to the z values
            colorscale='Viridis',
            opacity=0.8
        )
    )])

    # Set plot title and axis labels
    fig.update_layout(
        title='3D Scatter Plot of NxNx3 Points',
        scene=dict(
            xaxis_title='X',
            yaxis_title='Y',
            zaxis_title='Z'
        )
    )
    # Add scatter plot of the origin
    fig.add_trace(go.Scatter3d(
        x=[0],
        y=[0],
        z=[0],
        mode='markers',
        marker=dict(
            size=5,
            color='red',
            opacity=1.0
        ),
        name='Origin'
    ))

    # Add basis axes for visual guidance
    fig.add_trace(go.Scatter3d(
        x=[0, 50],
        y=[0, 0],
        z=[0, 0],
        mode='lines',
        line=dict(color='red', width=5),
        name='X-axis'
    ))

    fig.add_trace(go.Scatter3d(
        x=[0, 0],
        y=[0, 50],
        z=[0, 0],
        mode='lines',
        line=dict(color='green', width=5),
        name='Y-axis'
    ))

    fig.add_trace(go.Scatter3d(
        x=[0, 0],
        y=[0, 0],
        z=[0, 50],
        mode='lines',
        line=dict(color='blue', width=5),
        name='Z-axis'
    ))

    fig.add_trace(go.Scatter3d(
        x=[detector_center_pos[0], detector_center_pos[0] + detector_orientation[0,0] * 50],
        y=[detector_center_pos[1], detector_center_pos[1] + detector_orientation[1,0] * 50],
        z=[detector_center_pos[2], detector_center_pos[2] + detector_orientation[2,0] * 50],
        mode='lines',
        line=dict(color='red', width=5),
        name='X-axis-det'
        )
    )

    fig.add_trace(go.Scatter3d(
        x=[detector_center_pos[0], detector_center_pos[0] + detector_orientation[0,1] * 50],
        y=[detector_center_pos[1], detector_center_pos[1] + detector_orientation[1,1] * 50],
        z=[detector_center_pos[2], detector_center_pos[2] + detector_orientation[2,1] * 50],
        mode='lines',
        line=dict(color='green', width=5),
        name='Y-axis-det'
        )
    )

    fig.add_trace(go.Scatter3d(
        x=[detector_center_pos[0], detector_center_pos[0] + detector_orientation[0,2] * 50],
        y=[detector_center_pos[1], detector_center_pos[1] + detector_orientation[1,2] * 50],
        z=[detector_center_pos[2], detector_center_pos[2] + detector_orientation[2,2] * 50],
        mode='lines',
        line=dict(color='blue', width=5),
        name='Z-axis-det'
        )
    )

    # Set the camera position to match the orientation in the image
    fig.update_layout(
        scene_camera=dict(
            eye=dict(x=1.25, y=-1.25, z=1.25),  # Position of the camera
            up=dict(x=1, y=0, z=0),              # Up direction
            center=dict(x=0, y=0, z=0)           # Center point the camera looks at
        ),
        scene=dict(
            xaxis_title="x",
            yaxis_title="y",
            zaxis_title="z",
        ),
        scene_aspectmode='data'
    )
    # # Set the aspect ratio to be equal
    # fig.update_layout(
    #     scene_aspectmode='data'
    # )
    fig.show()

def visualize_detector_q_vectors(q_vectors):

    fig, axes = plt.subplots(1,3, figsize=(9,3))

    ax = axes[0]
    q_data = q_vectors[..., 0]
    ax.contourf(q_data, levels=20, linestyles='solid')
    contour = ax.contour(q_data, levels=20, linestyles='solid', colors='black')
    ax.clabel(contour, inline=True, fontsize=8, colors='black')
    ax.set_aspect('equal')

    ax.set_ylabel(r'$x$', fontsize=14)
    ax.set_xlabel(r'$z$', fontsize=14)
    ax.set_title(r'$q_x$', fontsize=14)

    ax = axes[1]
    q_data = q_vectors[..., 1]
    ax.contourf(q_data, levels=20, linestyles='solid')
    contour = ax.contour(q_data, levels=20, linestyles='solid', colors='black')
    ax.clabel(contour, inline=True, fontsize=8, colors='black')
    ax.set_aspect('equal')

    ax.set_ylabel(r'$x$', fontsize=14)
    ax.set_xlabel(r'$z$', fontsize=14)

    ax = axes[2]
    q_data = q_vectors[..., 2]
    ax.contourf(q_data, levels=20, linestyles='solid')
    contour = ax.contour(q_data, levels=20, linestyles='solid', colors='black')
    ax.clabel(contour, inline=True, fontsize=8, colors='black')
    ax.set_aspect('equal')

    ax.set_ylabel(r'$x$', fontsize=14)
    ax.set_xlabel(r'$z$', fontsize=14)

    fig.tight_layout()