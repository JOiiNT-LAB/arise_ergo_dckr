import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, EmitEvent, IncludeLaunchDescription,
                            RegisterEventHandler)
from launch.conditions import IfCondition
from launch.events import matches_action
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import LifecycleNode, Node
from launch_ros.event_handlers import OnStateTransition
from launch_ros.events.lifecycle import ChangeState
from launch_ros.parameter_descriptions import ParameterValue
from lifecycle_msgs.msg import Transition

THIS_DIR = os.path.dirname(os.path.realpath(__file__))


def generate_launch_description():
    use_rviz = DeclareLaunchArgument(
        'use_rviz',
        default_value='true',
        description='Start RViz2 for visualization (requires X11)')

    use_camera = DeclareLaunchArgument(
        'use_camera',
        default_value='true',
        description='Start the RealSense driver — set to false to feed the detector '
                    'from something else (a rosbag, a video republished on the camera topics)')

    use_depth = DeclareLaunchArgument(
        'use_depth',
        default_value='true',
        description='hri_body_detect reads the aligned depth (RealSense). false: position '
                    'estimated from the face, e.g. with a plain webcam (angles may differ)')

    use_webcam = DeclareLaunchArgument(
        'use_webcam',
        default_value='false',
        description='Feed the detector from a plain USB webcam (v4l2_camera) on the RealSense '
                    'topics, with approximate intrinsics. Use with use_camera:=false '
                    'use_depth:=false (./start.sh --webcam): no depth, so trunk, neck and arms '
                    'are not measured and their validity flags stay false')

    webcam_device = DeclareLaunchArgument(
        'webcam_device',
        default_value='/dev/video0',
        description='Video device of the webcam (use_webcam:=true)')

    use_orion = DeclareLaunchArgument(
        'use_orion',
        default_value='true',
        description='Start orion_bridge — set to false to test the ROS2 side without '
                    'writing to the FIWARE stack')

    tenant = DeclareLaunchArgument(
        'tenant',
        default_value='arise_ergo',
        description='NGSI-LD tenant orion_bridge writes to in the shared arise_fiware stack '
                    "(empty: Orion's default tenant, as in v1)")

    use_dds_enabler = DeclareLaunchArgument(
        'use_dds_enabler',
        default_value='false',
        description='Start record_publisher: the person followed on the fixed topic '
                    '/arise_ergo/operator/ergo_record, for the DDS Enabler of arise_fiware '
                    '(needs single_body:=true; published on the FIWARE DDS domain 50)')

    use_llm = DeclareLaunchArgument(
        'use_llm',
        default_value='false',
        description='Start ergo_advisor, which explains alerts with a local LLM '
                    "(needs the host's Ollama on port 11434 with gemma4:12b)")

    use_robot_reaction = DeclareLaunchArgument(
        'use_robot_reaction',
        default_value='false',
        description='Start ergo_robot_reaction: WARNING slows the ARISE arm, CRITICAL stops it, '
                    'notices on /operator_notice (run on the ARISE ROS_DOMAIN_ID)')

    session_id = DeclareLaunchArgument(
        'session_id',
        default_value='',
        description='Test session written in every ergo_data sample (e.g. op1_task1), '
                    'for validation/session_metrics.py; can also be changed at run time '
                    'with ros2 param set /ergodata_calculator session_id <id>')

    body_min_age = DeclareLaunchArgument(
        'body_min_age',
        default_value='1.0',
        description='Seconds a body id must be tracked before the ergonomic nodes act on '
                    'it. Raise it to stop short-lived tracker ids from creating entities')

    single_body = DeclareLaunchArgument(
        'single_body',
        default_value='true',
        description='Follow one person only, the body nearest to the camera (body_selector): '
                    'the tracker may change their id, Orion keeps the single entity '
                    'urn:ngsi-ld:ErgoData:operator. Set to false to follow everybody, '
                    'one entity per tracker id')
    is_single_body = PythonExpression(["'", LaunchConfiguration('single_body'), "' == 'true'"])

    body_selector = Node(
        package='arise_ergo_core',
        executable='body_selector',
        name='body_selector',
        output='screen',
        condition=IfCondition(LaunchConfiguration('single_body')))

    # Same value for every node that follows /humans/bodies/tracked: how long an id must
    # live before it counts, and where the ids come from (the one selected body, or all).
    min_age_params = [{
        'body_min_age': ParameterValue(LaunchConfiguration('body_min_age'), value_type=float),
        'tracked_topic': ParameterValue(
            PythonExpression(["'/humans/bodies/selected' if ", is_single_body,
                              " else '/humans/bodies/tracked'"]), value_type=str)}]

    realsense_camera = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_directory('realsense2_camera'),
                'launch', 'rs_launch.py')),
        # The detector reads the depth at a colour-image pixel (the hips), so the depth
        # has to be registered on the colour image: the driver's align_depth filter.
        launch_arguments={'align_depth.enable': 'true'}.items(),
        condition=IfCondition(LaunchConfiguration('use_camera')))

    # Webcam in place of the RealSense colour stream. The image is in camera_color_optical_frame
    # and camera_link is added with the RealSense's rotation, so body_selector and
    # ergodata_calculator find the frames they use with the RealSense.
    webcam = Node(
        package='v4l2_camera',
        executable='v4l2_camera_node',
        name='v4l2_camera',
        output='screen',
        parameters=[{
            'video_device': LaunchConfiguration('webcam_device'),
            'image_size': [640, 480],
            'camera_frame_id': 'camera_color_optical_frame',
            'camera_info_url': 'file://' + os.path.join(THIS_DIR, 'webcam_640x480.yaml'),
        }],
        remappings=[('image_raw', '/camera/camera/color/image_raw'),
                    ('camera_info', '/camera/camera/color/camera_info')],
        condition=IfCondition(LaunchConfiguration('use_webcam')))
    webcam_frame = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='webcam_frame',
        arguments=['--frame-id', 'camera_link', '--child-frame-id', 'camera_color_optical_frame',
                   '--qx', '-0.5', '--qy', '0.5', '--qz', '-0.5', '--qw', '0.5'],
        condition=IfCondition(LaunchConfiguration('use_webcam')))

    # Upstream hri_body_detect (ros4hri, 3.4.x) as a lifecycle node. Its own launch file
    # needs PAL's launch_pal and diagnostic_aggregator, which are not in this image, so
    # the node is started here with the RealSense topics. It publishes one random id per
    # track under /humans/bodies/<id>/, the ids of the people it follows are on
    # /humans/bodies/tracked.
    body_detect = LifecycleNode(
        package='hri_body_detect',
        executable='hri_body_detect',
        name='hri_body_detect',
        namespace='',
        output='both',
        emulate_tty=True,
        parameters=[{'use_depth': ParameterValue(LaunchConfiguration('use_depth'), value_type=bool),
                     'detection_conf_thresh': 0.5}],
        remappings=[
            ('image', '/camera/camera/color/image_raw'),
            ('camera_info', '/camera/camera/color/camera_info'),
            ('depth_image', '/camera/camera/aligned_depth_to_color/image_raw'),
            ('depth_info', '/camera/camera/aligned_depth_to_color/camera_info')])

    configure_body_detect = EmitEvent(event=ChangeState(
        lifecycle_node_matcher=matches_action(body_detect),
        transition_id=Transition.TRANSITION_CONFIGURE))

    activate_body_detect = RegisterEventHandler(OnStateTransition(
        target_lifecycle_node=body_detect, goal_state='inactive',
        entities=[EmitEvent(event=ChangeState(
            lifecycle_node_matcher=matches_action(body_detect),
            transition_id=Transition.TRANSITION_ACTIVATE))]))

    # human_ros4hri.rviz instead of the human_description one: that file is written for
    # the single id `default` (frames *_default, Fixed Frame body_default) and shows
    # nothing with real ids. This one has hri_rviz's displays (camera image with the 2D
    # skeletons, 3D skeletons, frames of the people) and TF, for every tracked body.
    rviz = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        arguments=['-d', os.path.join(THIS_DIR, 'human_ros4hri.rviz')],
        output='screen',
        condition=IfCondition(LaunchConfiguration('use_rviz')))

    ergodata_calculator = Node(
        package='arise_ergo_core',
        executable='ergodata_calculator',
        name='ergodata_calculator',
        # Trunk and neck are measured from skeleton2d and the aligned depth,
        # relative to the neutral posture reference in posture_reference.json
        # (next to this file). If the file is missing, the first person standing
        # still, upright and facing the camera sets it. Delete the file (or
        #   ros2 service call /ergodata_calculator/recalibrate_posture std_srvs/srv/Trigger)
        # after moving the camera.
        parameters=min_age_params + [{
            'posture_reference_file': '/home/ros_user/catkin_ws/launch/posture_reference.json',
            'session_id': ParameterValue(LaunchConfiguration('session_id'), value_type=str)}],
        remappings=[
            ('depth_image', '/camera/camera/aligned_depth_to_color/image_raw'),
            ('depth_info', '/camera/camera/aligned_depth_to_color/camera_info')],
        output='screen')

    rula_calculator = Node(
        package='arise_ergo_core',
        executable='rula_calculator',
        name='rula_calculator',
        parameters=min_age_params,
        output='screen')

    reba_calculator = Node(
        package='arise_ergo_core',
        executable='reba_calculator',
        name='reba_calculator',
        parameters=min_age_params,
        output='screen')

    ergo_alert = Node(
        package='arise_ergo_core',
        executable='ergo_alert',
        name='ergo_alert',
        # Thresholds are the node defaults (WARNING 5, CRITICAL 6, see alert_lib).
        parameters=min_age_params,
        output='screen')

    ergo_advisor = Node(
        package='arise_ergo_core',
        executable='ergo_advisor',
        name='ergo_advisor',
        parameters=min_age_params,
        output='screen',
        condition=IfCondition(LaunchConfiguration('use_llm')))

    ergo_robot_reaction = Node(
        package='arise_ergo_core',
        executable='ergo_robot_reaction',
        name='ergo_robot_reaction',
        parameters=min_age_params,
        output='screen',
        condition=IfCondition(LaunchConfiguration('use_robot_reaction')))

    orion_bridge = Node(
        package='arise_ergo_core',
        executable='orion_bridge',
        name='orion_bridge',
        parameters=min_age_params + [{
            'entity_name': ParameterValue(
                PythonExpression(["'operator' if ", is_single_body, " else ''"]),
                value_type=str),
            'tenant': ParameterValue(LaunchConfiguration('tenant'), value_type=str)}],
        output='screen',
        condition=IfCondition(LaunchConfiguration('use_orion')))

    record_publisher = Node(
        package='arise_ergo_core',
        executable='record_publisher',
        name='record_publisher',
        parameters=min_age_params,
        output='screen',
        condition=IfCondition(LaunchConfiguration('use_dds_enabler')))

    return LaunchDescription([
        use_rviz,
        use_camera,
        use_depth,
        use_webcam,
        webcam_device,
        use_orion,
        tenant,
        use_llm,
        use_dds_enabler,
        use_robot_reaction,
        body_min_age,
        session_id,
        single_body,
        realsense_camera,
        webcam,
        webcam_frame,
        body_detect,
        configure_body_detect,
        activate_body_detect,
        body_selector,
        rviz,
        ergodata_calculator,
        rula_calculator,
        reba_calculator,
        ergo_alert,
        ergo_advisor,
        ergo_robot_reaction,
        orion_bridge,
        record_publisher,
    ])
