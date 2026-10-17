#include <moveit/planning_scene/planning_scene.h>
#include <moveit/planning_scene_interface/planning_scene_interface.h>
#include <moveit/task_constructor/solvers.h>
#include <moveit/task_constructor/stages.h>
#include <moveit/task_constructor/task.h>
#include <tf2/LinearMath/Quaternion.h>

#include <rclcpp/rclcpp.hpp>
#include <rclcpp_action/rclcpp_action.hpp>
#include <tf2_eigen/tf2_eigen.hpp>
#include <tf2_geometry_msgs/tf2_geometry_msgs.hpp>

#include "arm_mtc/action/mtc_task.hpp"

static const rclcpp::Logger LOGGER = rclcpp::get_logger("mtc_node");
namespace mtc = moveit::task_constructor;

class PickAndPlaceNode {
 public:
  using MtcTask = arm_mtc::action::MtcTask;
  using GoalHandleMtcTask = rclcpp_action::ServerGoalHandle<MtcTask>;

  PickAndPlaceNode(const rclcpp::NodeOptions& options) : node_{std::make_shared<rclcpp::Node>("pick_and_place_node", options)} {
    // Cria os dois Action Servers
    pick_action_server_ = rclcpp_action::create_server<MtcTask>(node_, "/do_pick", std::bind(&PickAndPlaceNode::handle_goal, this, std::placeholders::_1, std::placeholders::_2),
                                                                std::bind(&PickAndPlaceNode::handle_cancel, this, std::placeholders::_1),
                                                                std::bind(&PickAndPlaceNode::handle_pick_accepted, this, std::placeholders::_1));

    place_action_server_ = rclcpp_action::create_server<MtcTask>(node_, "/do_place", std::bind(&PickAndPlaceNode::handle_goal, this, std::placeholders::_1, std::placeholders::_2),
                                                                 std::bind(&PickAndPlaceNode::handle_cancel, this, std::placeholders::_1),
                                                                 std::bind(&PickAndPlaceNode::handle_place_accepted, this, std::placeholders::_1));

    RCLCPP_INFO(LOGGER, "Action Servers '/do_pick' e '/do_place' estao ONLINE e aguardando Python!");
  }

  rclcpp::node_interfaces::NodeBaseInterface::SharedPtr getNodeBaseInterface() { return node_->get_node_base_interface(); }

  void setupPlanningScene() {
    moveit_msgs::msg::CollisionObject object;
    object.id = "object";
    object.header.frame_id = "base_arm";
    object.primitives.resize(1);
    object.primitives[0].type = shape_msgs::msg::SolidPrimitive::CYLINDER;
    object.primitives[0].dimensions = {0.1, 0.02};
    geometry_msgs::msg::Pose pose;
    pose.position.x = -0.4;
    pose.position.y = 0.3;
    pose.position.z = 0.15;
    pose.orientation.w = 1.0;
    object.pose = pose;

    moveit_msgs::msg::CollisionObject table;
    table.id = "table";
    table.header.frame_id = "base_arm";
    table.primitives.resize(1);
    table.primitives[0].type = shape_msgs::msg::SolidPrimitive::BOX;
    table.primitives[0].dimensions = {0.1, 0.1, 0.30};
    geometry_msgs::msg::Pose table_pose;
    table_pose.position.x = -0.4;
    table_pose.position.y = 0.3;
    table_pose.position.z = -0.05;
    table_pose.orientation.w = 1.0;
    table.pose = table_pose;

    moveit_msgs::msg::CollisionObject table2;
    table2.id = "table2";
    table2.header.frame_id = "base_arm";
    table2.primitives.resize(1);
    table2.primitives[0].type = shape_msgs::msg::SolidPrimitive::BOX;
    table2.primitives[0].dimensions = {0.1, 0.1, 0.30};
    geometry_msgs::msg::Pose table2_pose;
    table2_pose.position.x = -0.4;
    table2_pose.position.y = -0.3;
    table2_pose.position.z = -0.05;
    table2_pose.orientation.w = 1.0;
    table2.pose = table2_pose;

    moveit::planning_interface::PlanningSceneInterface psi;
    psi.applyCollisionObject(object);
    psi.applyCollisionObject(table);
    psi.applyCollisionObject(table2);
  }

 private:
  rclcpp::Node::SharedPtr node_;
  rclcpp_action::Server<MtcTask>::SharedPtr pick_action_server_;
  rclcpp_action::Server<MtcTask>::SharedPtr place_action_server_;

  const std::string arm_group_name = "arm";
  const std::string hand_group_name = "gripper";
  const std::string hand_frame = "wrist_pan_link";

  // LÓGICA DO ACTION SERVER

  rclcpp_action::GoalResponse handle_goal(const rclcpp_action::GoalUUID& uuid, std::shared_ptr<const MtcTask::Goal> goal) {
    RCLCPP_INFO(LOGGER, "Recebido pedido de movimento para X: %.2f, Y: %.2f", goal->target_pose.position.x, goal->target_pose.position.y);
    (void)uuid;
    return rclcpp_action::GoalResponse::ACCEPT_AND_EXECUTE;
  }

  rclcpp_action::CancelResponse handle_cancel(const std::shared_ptr<GoalHandleMtcTask> goal_handle) {
    RCLCPP_INFO(LOGGER, "Cancelamento solicitado!");
    (void)goal_handle;
    return rclcpp_action::CancelResponse::ACCEPT;
  }

  void handle_pick_accepted(const std::shared_ptr<GoalHandleMtcTask> goal_handle) { std::thread{std::bind(&PickAndPlaceNode::execute_pick, this, goal_handle)}.detach(); }

  void handle_place_accepted(const std::shared_ptr<GoalHandleMtcTask> goal_handle) { std::thread{std::bind(&PickAndPlaceNode::execute_place, this, goal_handle)}.detach(); }

  void execute_pick(const std::shared_ptr<GoalHandleMtcTask> goal_handle) {
    auto result = std::make_shared<MtcTask::Result>();
    auto goal = goal_handle->get_goal();

    // ATUALIZA O OBJETO NO MUNDO VIRTUAL ANTES DE AGARRAR

    moveit::planning_interface::PlanningSceneInterface psi;
    moveit_msgs::msg::CollisionObject object;
    object.id = "object";
    object.header.frame_id = "base_arm";
    object.pose = goal->target_pose;
    object.operation = moveit_msgs::msg::CollisionObject::MOVE;
    psi.applyCollisionObject(object);

    RCLCPP_INFO(LOGGER, "Iniciando calculo do PICK via MTC...");
    mtc::Task task_pick = createPickTask(goal->target_pose);

    try {
      task_pick.init();
    } catch (mtc::InitStageException& e) {
      result->success = false;
      result->message = "Falha na inicializacao";
      goal_handle->abort(result);
      return;
    }

    if (!task_pick.plan(5)) {
      result->success = false;
      result->message = "Falha no planejamento (sem IK)";
      goal_handle->abort(result);
      return;
    }

    auto execution_result = task_pick.execute(*task_pick.solutions().front());
    if (execution_result.val != moveit_msgs::msg::MoveItErrorCodes::SUCCESS) {
      result->success = false;
      result->message = "Falha ao executar na vida real";
      goal_handle->abort(result);
      return;
    }

    result->success = true;
    result->message = "Pick Concluido!";
    goal_handle->succeed(result);
  }

  void execute_place(const std::shared_ptr<GoalHandleMtcTask> goal_handle) {
    auto result = std::make_shared<MtcTask::Result>();
    auto goal = goal_handle->get_goal();

    RCLCPP_INFO(LOGGER, "Iniciando calculo do PLACE via MTC...");
    mtc::Task task_place = createPlaceTask(goal->target_pose);

    try {
      task_place.init();
    } catch (mtc::InitStageException& e) {
      result->success = false;
      result->message = "Falha na inicializacao";
      goal_handle->abort(result);
      return;
    }

    if (!task_place.plan(5)) {
      result->success = false;
      result->message = "Falha no planejamento (sem IK)";
      goal_handle->abort(result);
      return;
    }

    auto execution_result = task_place.execute(*task_place.solutions().front());
    if (execution_result.val != moveit_msgs::msg::MoveItErrorCodes::SUCCESS) {
      result->success = false;
      result->message = "Falha ao executar na vida real";
      goal_handle->abort(result);
      return;
    }

    result->success = true;
    result->message = "Place Concluido!";
    goal_handle->succeed(result);
  }

  mtc::Task createPickTask(geometry_msgs::msg::Pose pick_pose) {
    (void)pick_pose;
    mtc::Task task;
    task.stages()->setName("B26 Pick Task");
    task.loadRobotModel(node_);

    task.setProperty("group", arm_group_name);
    task.setProperty("eef", hand_group_name);
    task.setProperty("ik_frame", hand_frame);

    auto sampling_planner = std::make_shared<mtc::solvers::PipelinePlanner>(node_);
    auto interpolation_planner = std::make_shared<mtc::solvers::JointInterpolationPlanner>();
    auto cartesian_planner = std::make_shared<mtc::solvers::CartesianPath>();
    cartesian_planner->setMaxVelocityScalingFactor(1.0);
    cartesian_planner->setMaxAccelerationScalingFactor(1.0);
    cartesian_planner->setStepSize(.005);

    mtc::Stage* current_state_ptr = nullptr;
    auto stage_state_current = std::make_unique<mtc::stages::CurrentState>("current");
    current_state_ptr = stage_state_current.get();
    task.add(std::move(stage_state_current));

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("go to initial home", interpolation_planner);
      stage->setGroup(arm_group_name);
      stage->setGoal("home");
      task.add(std::move(stage));
    }

    auto stage_open_hand = std::make_unique<mtc::stages::MoveTo>("open hand", interpolation_planner);
    stage_open_hand->setGroup(hand_group_name);
    stage_open_hand->setGoal("open");
    task.add(std::move(stage_open_hand));

    auto stage_move_to_pick = std::make_unique<mtc::stages::Connect>("move to pick", mtc::stages::Connect::GroupPlannerVector{std::make_pair(arm_group_name, sampling_planner)});
    stage_move_to_pick->setTimeout(5.0);
    stage_move_to_pick->properties().configureInitFrom(mtc::Stage::PARENT);
    task.add(std::move(stage_move_to_pick));

    auto grasp = std::make_unique<mtc::SerialContainer>("pick object");
    task.properties().exposeTo(grasp->properties(), {"eef", "group", "ik_frame"});
    grasp->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group", "ik_frame"});

    {
      auto stage = std::make_unique<mtc::stages::MoveRelative>("approach object", cartesian_planner);
      stage->properties().set("marker_ns", "approach_object");
      stage->properties().set("link", hand_frame);
      stage->properties().configureInitFrom(mtc::Stage::PARENT, {"group"});
      stage->setMinMaxDistance(0.02, 0.10);
      geometry_msgs::msg::Vector3Stamped vec;
      vec.header.frame_id = hand_frame;
      vec.vector.x = 1.0;
      stage->setDirection(vec);
      grasp->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::GenerateGraspPose>("generate grasp pose");
      stage->properties().configureInitFrom(mtc::Stage::PARENT);
      stage->setPreGraspPose("open");
      stage->setObject("object");
      stage->setAngleDelta(M_PI / 12);
      stage->setMonitoredStage(current_state_ptr);

      Eigen::Isometry3d grasp_frame_transform = Eigen::Isometry3d::Identity();
      Eigen::AngleAxisd rot1(-M_PI / 2, Eigen::Vector3d::UnitY());
      Eigen::AngleAxisd rot2(M_PI / 2, Eigen::Vector3d::UnitZ());
      grasp_frame_transform.linear() = (rot2 * rot1).toRotationMatrix();
      grasp_frame_transform.translation().z() = 0.10;

      auto wrapper = std::make_unique<mtc::stages::ComputeIK>("grasp pose IK", std::move(stage));
      wrapper->setMaxIKSolutions(200);
      wrapper->setMinSolutionDistance(1.0);
      wrapper->setIKFrame(grasp_frame_transform, hand_frame);
      wrapper->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group"});
      wrapper->properties().configureInitFrom(mtc::Stage::INTERFACE, {"target_pose"});
      grasp->insert(std::move(wrapper));
    }

    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("allow collision");
      stage->allowCollisions("object", std::vector<std::string>{"left_gripper_link", "right_gripper_link", "left_finger_link", "right_finger_link", "wrist_pan_link"}, true);
      grasp->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("close hand", interpolation_planner);
      stage->setGroup(hand_group_name);
      stage->setGoal("close");
      grasp->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("attach object");
      stage->attachObject("object", hand_frame);
      grasp->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::MoveRelative>("lift object", cartesian_planner);
      stage->properties().configureInitFrom(mtc::Stage::PARENT, {"group"});
      stage->setMinMaxDistance(0.05, 0.2);
      stage->setIKFrame(hand_frame);
      stage->properties().set("marker_ns", "lift_object");
      geometry_msgs::msg::Vector3Stamped vec;
      vec.header.frame_id = "base_arm";
      vec.vector.z = 1.0;
      stage->setDirection(vec);
      grasp->insert(std::move(stage));
    }

    task.add(std::move(grasp));

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("return home pick", interpolation_planner);
      stage->setGroup(arm_group_name);
      stage->setGoal("home");
      task.add(std::move(stage));
    }

    return task;
  }

  mtc::Task createPlaceTask(geometry_msgs::msg::Pose place_pose) {
    mtc::Task task;
    task.stages()->setName("B26 Place Task");
    task.loadRobotModel(node_);

    task.setProperty("group", arm_group_name);
    task.setProperty("eef", hand_group_name);
    task.setProperty("ik_frame", hand_frame);

    auto sampling_planner = std::make_shared<mtc::solvers::PipelinePlanner>(node_);
    auto interpolation_planner = std::make_shared<mtc::solvers::JointInterpolationPlanner>();
    auto cartesian_planner = std::make_shared<mtc::solvers::CartesianPath>();
    cartesian_planner->setMaxVelocityScalingFactor(1.0);
    cartesian_planner->setMaxAccelerationScalingFactor(1.0);
    cartesian_planner->setStepSize(.005);

    mtc::Stage* current_state_ptr = nullptr;
    auto stage_state_current = std::make_unique<mtc::stages::CurrentState>("current with object");
    current_state_ptr = stage_state_current.get();
    task.add(std::move(stage_state_current));

    {
      auto stage = std::make_unique<mtc::stages::Connect>("move to place", mtc::stages::Connect::GroupPlannerVector{{arm_group_name, sampling_planner}});
      stage->setTimeout(5.0);
      stage->properties().configureInitFrom(mtc::Stage::PARENT);
      task.add(std::move(stage));
    }

    auto place = std::make_unique<mtc::SerialContainer>("place object");
    task.properties().exposeTo(place->properties(), {"eef", "group", "ik_frame"});
    place->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group", "ik_frame"});

    {
      auto stage = std::make_unique<mtc::stages::GeneratePlacePose>("generate place pose");

      stage->properties().configureInitFrom(mtc::Stage::PARENT);
      stage->setObject("object");
      geometry_msgs::msg::PoseStamped place_pose_stamped;
      place_pose_stamped.header.frame_id = "base_arm";
      place_pose_stamped.pose = place_pose;

      stage->setPose(place_pose_stamped);
      stage->setMonitoredStage(current_state_ptr);

      Eigen::Isometry3d place_frame_transform = Eigen::Isometry3d::Identity();

      Eigen::AngleAxisd rot1(-M_PI / 2, Eigen::Vector3d::UnitY());
      Eigen::AngleAxisd rot2(M_PI / 2, Eigen::Vector3d::UnitZ());

      place_frame_transform.linear() = (rot2 * rot1).toRotationMatrix();
      place_frame_transform.translation().z() = 0.10;

      auto wrapper = std::make_unique<mtc::stages::ComputeIK>("place pose IK", std::move(stage));

      wrapper->setMaxIKSolutions(200);
      wrapper->setMinSolutionDistance(1.0);
      wrapper->setIKFrame(place_frame_transform, hand_frame);

      wrapper->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group"});
      wrapper->properties().configureInitFrom(mtc::Stage::INTERFACE, {"target_pose"});

      place->insert(std::move(wrapper));
    }

    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("allow collision place");
      stage->allowCollisions("object", "table2", true);
      place->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("open hand", interpolation_planner);
      stage->setGroup(hand_group_name);
      stage->setGoal("open");
      place->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("detach object");
      stage->detachObject("object", hand_frame);
      place->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::MoveRelative>("retreat after place", cartesian_planner);
      stage->properties().configureInitFrom(mtc::Stage::PARENT, {"group"});
      stage->setMinMaxDistance(0.05, 0.1);
      stage->setIKFrame(hand_frame);
      geometry_msgs::msg::Vector3Stamped vec;
      vec.header.frame_id = "base_arm";
      vec.vector.z = 1.0;
      stage->setDirection(vec);
      place->insert(std::move(stage));
    }

    task.add(std::move(place));

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("return home final", interpolation_planner);
      stage->setGroup(arm_group_name);
      stage->setGoal("home");
      task.add(std::move(stage));
    }

    return task;
  }
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::NodeOptions options;
  options.automatically_declare_parameters_from_overrides(true);

  auto node = std::make_shared<PickAndPlaceNode>(options);

  node->setupPlanningScene();

  // Executa o Executor que vai manter os Action Servers ativos
  rclcpp::executors::MultiThreadedExecutor executor;
  executor.add_node(node->getNodeBaseInterface());
  executor.spin();

  rclcpp::shutdown();
  return 0;
}