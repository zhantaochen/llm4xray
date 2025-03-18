# Copyright (c) 2022-2025, The Isaac Lab Project Developers.
# All rights reserved.
#
# SPDX-License-Identifier: BSD-3-Clause

# To run this script:
# python scripts/rl_beamline/xray_beamline_env_cfg.py --enable_cameras

import argparse

from isaaclab.app import AppLauncher

# add argparse arguments
parser = argparse.ArgumentParser(description="Tutorial on using the interactive scene interface.")
parser.add_argument("--num_envs", type=int, default=1, help="Number of environments to spawn.")
# parser.add_argument("--enable_cameras", type=bool, default=True, help="Enable camera rendering or not.")
# append AppLauncher cli args
AppLauncher.add_app_launcher_args(parser)
# parse the arguments
args_cli = parser.parse_args()

# launch omniverse app
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import math
import numpy as np
import torch

import isaaclab.sim as sim_utils
import isaacsim.core.utils.prims as prim_utils

from isaaclab.assets import ArticulationCfg, AssetBaseCfg, RigidObject, RigidObjectCfg
from isaaclab.envs import ManagerBasedRLEnvCfg
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import ObservationGroupCfg as ObsGroup
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import RewardTermCfg as RewTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.managers import TerminationTermCfg as DoneTerm
from isaaclab.scene import InteractiveScene, InteractiveSceneCfg
from isaaclab.sensors import CameraCfg, ContactSensorCfg, RayCasterCfg, patterns
from isaaclab.sensors.camera import Camera, CameraCfg
from isaaclab.sim import SimulationContext
from isaaclab.utils import configclass

from pxr import UsdGeom


# import isaaclab_tasks.manager_based.classic.cartpole.mdp as mdp

import carb
import cv2

##
# Pre-defined configs
##
from isaaclab_assets.robots.franka import FRANKA_PANDA_CFG  # isort:skip

##
# Scene definition
##

@configclass
class XrayBeamlineSceneCfg(InteractiveSceneCfg):
    """Configuration for a x-ray beamline scene."""

    # ground plane
    ground = AssetBaseCfg(
        prim_path="/World/ground",
        spawn=sim_utils.GroundPlaneCfg(size=(100.0, 100.0)),
    )

    # robot arm
    robot: ArticulationCfg = FRANKA_PANDA_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot")

    # lights
    dome_light = AssetBaseCfg(
        prim_path="/World/DomeLight",
        spawn=sim_utils.DomeLightCfg(color=(0.9, 0.9, 0.9), intensity=500.0),
    )

    # Camera that will act as the detector sensor
    # prim_utils.create_prim("/World/Origin_00", "Xform")
    # detector_camera = CameraCfg(
    #     prim_path="/World/Origin_.*/CameraSensor",
    #     update_period=0.1,
    #     height=480,
    #     width=480,
    #     data_types=["rgb"],
    #     spawn=sim_utils.PinholeCameraCfg(
    #         focal_length=24.0, 
    #         focus_distance=400.0, 
    #         horizontal_aperture=20.955, 
    #         clipping_range=(0.1, 1.0e5)
    #     ),
    #     # Position the camera at the center of the detector facing forward
    #     offset=CameraCfg.OffsetCfg(
    #         pos=(0.0, 0.0, 0.0),  
    #         rot=(0.5, -0.5, 0.5, -0.5),  # Adjust as needed
    #         convention="xyzw"
    #     ),
    # )

    # Define the camera configuration
    detector_camera = CameraCfg(
        # prim_path="/World/Franka/camera",
        prim_path="{ENV_REGEX_NS}/Robot/panda_hand/camera",
        update_period=0.1,
        height=480,
        width=480,
        data_types=["rgb"],
        spawn=sim_utils.PinholeCameraCfg(
            focal_length=24.0,
            focus_distance=400.0,
            horizontal_aperture=20.955,
            clipping_range=(0.1, 1.0e5)
        ),
        offset=CameraCfg.OffsetCfg(
            pos=(0.25, 0.25, 0.015),  # Position offset from the attachment point
            rot=(0.5, -0.5, 0.5, -0.5),  # Adjust as needed
            convention="xyzw"
        ),
    )

# ##
# # MDP settings
# ##


# @configclass
# class ActionsCfg:
#     """Action specifications for the MDP."""

#     joint_effort = mdp.JointEffortActionCfg(asset_name="robot", joint_names=["slider_to_cart"], scale=100.0)


# @configclass
# class ObservationsCfg:
#     """Observation specifications for the MDP."""

#     @configclass
#     class PolicyCfg(ObsGroup):
#         """Observations for policy group."""

#         # observation terms (order preserved)
#         joint_pos_rel = ObsTerm(func=mdp.joint_pos_rel)
#         joint_vel_rel = ObsTerm(func=mdp.joint_vel_rel)

#         def __post_init__(self) -> None:
#             self.enable_corruption = False
#             self.concatenate_terms = True

#     # observation groups
#     policy: PolicyCfg = PolicyCfg()


# @configclass
# class EventCfg:
#     """Configuration for events."""

#     # reset
#     reset_cart_position = EventTerm(
#         func=mdp.reset_joints_by_offset,
#         mode="reset",
#         params={
#             "asset_cfg": SceneEntityCfg("robot", joint_names=["slider_to_cart"]),
#             "position_range": (-1.0, 1.0),
#             "velocity_range": (-0.5, 0.5),
#         },
#     )

#     reset_pole_position = EventTerm(
#         func=mdp.reset_joints_by_offset,
#         mode="reset",
#         params={
#             "asset_cfg": SceneEntityCfg("robot", joint_names=["cart_to_pole"]),
#             "position_range": (-0.25 * math.pi, 0.25 * math.pi),
#             "velocity_range": (-0.25 * math.pi, 0.25 * math.pi),
#         },
#     )


# @configclass
# class RewardsCfg:
#     """Reward terms for the MDP."""

#     # (1) Constant running reward
#     alive = RewTerm(func=mdp.is_alive, weight=1.0)
#     # (2) Failure penalty
#     terminating = RewTerm(func=mdp.is_terminated, weight=-2.0)
#     # (3) Primary task: keep pole upright
#     pole_pos = RewTerm(
#         func=mdp.joint_pos_target_l2,
#         weight=-1.0,
#         params={"asset_cfg": SceneEntityCfg("robot", joint_names=["cart_to_pole"]), "target": 0.0},
#     )
#     # (4) Shaping tasks: lower cart velocity
#     cart_vel = RewTerm(
#         func=mdp.joint_vel_l1,
#         weight=-0.01,
#         params={"asset_cfg": SceneEntityCfg("robot", joint_names=["slider_to_cart"])},
#     )
#     # (5) Shaping tasks: lower pole angular velocity
#     pole_vel = RewTerm(
#         func=mdp.joint_vel_l1,
#         weight=-0.005,
#         params={"asset_cfg": SceneEntityCfg("robot", joint_names=["cart_to_pole"])},
#     )


# @configclass
# class TerminationsCfg:
#     """Termination terms for the MDP."""

#     # (1) Time out
#     time_out = DoneTerm(func=mdp.time_out, time_out=True)
#     # (2) Cart out of bounds
#     cart_out_of_bounds = DoneTerm(
#         func=mdp.joint_pos_out_of_manual_limit,
#         params={"asset_cfg": SceneEntityCfg("robot", joint_names=["slider_to_cart"]), "bounds": (-3.0, 3.0)},
#     )


# ##
# # Environment configuration
# ##


# @configclass
# class XrayBeamlineEnvCfg(ManagerBasedRLEnvCfg):
#     """Configuration for the cartpole environment."""

#     # Scene settings
#     scene: CartpoleSceneCfg = CartpoleSceneCfg(num_envs=4, env_spacing=4.0)
#     # Basic settings
#     observations: ObservationsCfg = ObservationsCfg()
#     actions: ActionsCfg = ActionsCfg()
#     events: EventCfg = EventCfg()
#     # MDP settings
#     rewards: RewardsCfg = RewardsCfg()
#     terminations: TerminationsCfg = TerminationsCfg()

#     # Post initialization
#     def __post_init__(self) -> None:
#         """Post initialization."""
#         # general settings
#         self.decimation = 2
#         self.episode_length_s = 5
#         # viewer settings
#         self.viewer.eye = (8.0, 0.0, 5.0)
#         # simulation settings
#         self.sim.dt = 1 / 120
#         self.sim.render_interval = self.decimation


def run_simulator(sim: sim_utils.SimulationContext, scene: InteractiveScene):
    """Runs the simulation loop."""
    # Extract scene entities
    # note: we only do this here for readability.
    robot = scene["robot"]
    camera = scene["detector_camera"]
    # Define simulation stepping
    sim_dt = sim.get_physics_dt()
    count = 0

    # end_effector_transform = robot.GetPrim().GetAttribute('xformOp:transform').Get()
    # camera.GetPrim().GetAttribute('xformOp:transform').Set(end_effector_transform)

    # Simulation loop
    while simulation_app.is_running():
        # Reset
        if count % 500 == 0:
            # reset counter
            count = 0
            # reset the scene entities
            # root state
            # we offset the root state by the origin since the states are written in simulation world frame
            # if this is not done, then the robots will be spawned at the (0, 0, 0) of the simulation world
            root_state = robot.data.default_root_state.clone()
            root_state[:, :3] += scene.env_origins
            robot.write_root_pose_to_sim(root_state[:, :7])
            robot.write_root_velocity_to_sim(root_state[:, 7:])
            # set joint positions with some noise
            joint_pos, joint_vel = robot.data.default_joint_pos.clone(), robot.data.default_joint_vel.clone()
            joint_pos += torch.rand_like(joint_pos) * 0.1
            robot.write_joint_state_to_sim(joint_pos, joint_vel)
            # clear internal buffers
            scene.reset()
            print("[INFO]: Resetting robot state...")


        # Apply random action
        # -- generate random joint efforts
        efforts = torch.randn_like(robot.data.joint_pos) * 5.0
        # -- apply action to the robot
        robot.set_joint_effort_target(efforts)
        # -- write data to sim
        scene.write_data_to_sim()
        # Perform step
        sim.step()
        # Increment counter
        count += 1
        # Update buffers

        # Update camera data
        camera.update(dt=sim.get_physics_dt())

        # if count % 100 == 0:
        #     rgb_image = camera.data.output["rgb"][0]  # Remove alpha channel
        #     rgb_image = (rgb_image * 255).clone().long().cpu().detach().numpy()  # Convert to 8-bit

        #     # Save images
        #     # rgb_filename = f"./output_images/rgb.png"
        #     rgb_filename = f"/home/zhantao/Dropbox/SLAC/research/RL_beamline/RL_Beamline_Toy_Example/scripts/rl_beamline/output_images/rgb_{count}.png"

        #     cv2.imwrite(rgb_filename, rgb_image)

        #     carb.log_info(f"Saved images: {rgb_filename}")
        #     print(f"Saved images: {rgb_filename}")

        # Print camera info
        print(f"----count: {count:d}-----")
        print(camera)
        if "rgb" in camera.data.output.keys():
            print("Received shape of rgb image        : ", camera.data.output["rgb"].shape)
        if "distance_to_image_plane" in camera.data.output.keys():
            print("Received shape of depth image      : ", camera.data.output["distance_to_image_plane"].shape)
        if "normals" in camera.data.output.keys():
            print("Received shape of normals          : ", camera.data.output["normals"].shape)
        if "semantic_segmentation" in camera.data.output.keys():
            print("Received shape of semantic segm.   : ", camera.data.output["semantic_segmentation"].shape)
        if "instance_segmentation_fast" in camera.data.output.keys():
            print("Received shape of instance segm.   : ", camera.data.output["instance_segmentation_fast"].shape)
        if "instance_id_segmentation_fast" in camera.data.output.keys():
            print("Received shape of instance id segm.: ", camera.data.output["instance_id_segmentation_fast"].shape)
        print("-------------------------------")

        scene.update(sim_dt)

def main():
    """Main function."""
    # Load kit helper
    sim_cfg = sim_utils.SimulationCfg(device=args_cli.device)
    sim = SimulationContext(sim_cfg)
    # Set main camera
    sim.set_camera_view([2.5, 2.5, 2.5], [0.0, 0.0, 0.0])
    # Design scene
    scene_cfg = XrayBeamlineSceneCfg(num_envs=args_cli.num_envs, env_spacing=2.0)
    scene = InteractiveScene(scene_cfg)
    # Play the simulator
    sim.reset()
    # Now we are ready!
    print("[INFO]: Setup complete...")
    # Run the simulator
    run_simulator(sim, scene)


if __name__ == "__main__":
    # run the main function
    main()
    # close sim app
    simulation_app.close()