"""Run the ergonomic pipeline against a synthetic body, with no camera attached.

Same node chain as arise_ergo.launch.py, but `fake_body_publisher.py` replaces
the RealSense camera and hri_body_detect. Useful to check the calculators, the
alert node and the Orion bridge on a machine with no RealSense, or in CI.
"""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

THIS_DIR = os.path.dirname(os.path.realpath(__file__))


def generate_launch_description():
    use_rviz = DeclareLaunchArgument(
        'use_rviz',
        default_value='false',
        description='Start RViz2 to look at the synthetic skeleton (requires X11)')

    use_orion = DeclareLaunchArgument(
        'use_orion',
        default_value='true',
        description='Start orion_bridge — set to false to test the ROS2 side '
                    'without the FIWARE stack running')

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

    body_ids = DeclareLaunchArgument(
        'body_ids',
        default_value="['default']",
        description="ROS4HRI body ids simulated by the fixture, e.g. \"['a', 'b']\" "
                    "to test several people at once")

    session_id = DeclareLaunchArgument(
        'session_id',
        default_value='',
        description='Test session written in every ergo_data sample (e.g. op1_task1), '
                    'for validation/session_metrics.py; can also be changed at run time '
                    'with ros2 param set /ergodata_calculator session_id <id>')

    body_min_age = DeclareLaunchArgument(
        'body_min_age',
        default_value='1.0',
        description='Seconds a body id must be tracked before the ergonomic nodes act on it')

    single_body = DeclareLaunchArgument(
        'single_body',
        default_value='false',
        description='Follow one body only (body_selector: the nearest to the camera) and '
                    'write it to the single Orion entity urn:ngsi-ld:ErgoData:operator, '
                    'as arise_ergo.launch.py does by default')
    is_single_body = PythonExpression(["'", LaunchConfiguration('single_body'), "' == 'true'"])

    body_selector = Node(
        package='arise_ergo_core',
        executable='body_selector',
        name='body_selector',
        output='screen',
        condition=IfCondition(LaunchConfiguration('single_body')))

    out_of_view = DeclareLaunchArgument(
        'out_of_view',
        default_value='0.0',
        description='Seconds the synthetic bodies leave the view after each posture '
                    'cycle (0 = never), to exercise the out-of-view marking')

    min_age_params = [{
        'body_min_age': ParameterValue(LaunchConfiguration('body_min_age'), value_type=float),
        'tracked_topic': ParameterValue(
            PythonExpression(["'/humans/bodies/selected' if ", is_single_body,
                              " else '/humans/bodies/tracked'"]), value_type=str)}]

    fake_body = ExecuteProcess(
        cmd=['python3', os.path.join(THIS_DIR, 'fake_body_publisher.py'),
             '--ros-args', '-p', ['body_ids:=', LaunchConfiguration('body_ids')],
             '-p', ['out_of_view:=', LaunchConfiguration('out_of_view')]],
        name='fake_body_publisher',
        output='screen')

    # The fixture publishes the ids and the tf frames of each body, not their URDF, so
    # of the displays in human_ros4hri.rviz only TF shows something (the frames of the
    # synthetic skeletons); there is no camera image.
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
        # The fixture's tf skeleton is the posture itself: every angle is valid.
        parameters=min_age_params + [{
            'posture_from_tf': True,
            'session_id': ParameterValue(LaunchConfiguration('session_id'), value_type=str)}],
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
        parameters=min_age_params,
        output='screen')

    ergo_advisor = Node(
        package='arise_ergo_core',
        executable='ergo_advisor',
        name='ergo_advisor',
        parameters=min_age_params,
        output='screen',
        condition=IfCondition(LaunchConfiguration('use_llm')))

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
        use_llm,
        use_dds_enabler,
        use_orion,
        tenant,
        body_ids,
        body_min_age,
        session_id,
        single_body,
        out_of_view,
        fake_body,
        body_selector,
        rviz,
        ergodata_calculator,
        rula_calculator,
        reba_calculator,
        ergo_alert,
        ergo_advisor,
        orion_bridge,
        record_publisher,
    ])
