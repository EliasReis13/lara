#include <moveit/planning_scene/planning_scene.h>
#include <moveit/planning_scene_interface/planning_scene_interface.h>
#include <moveit/task_constructor/solvers.h>
#include <moveit/task_constructor/stages.h>
#include <moveit/task_constructor/task.h>

#include <rclcpp/rclcpp.hpp>
#include <tf2_eigen/tf2_eigen.hpp>
#include <tf2_geometry_msgs/tf2_geometry_msgs.hpp>

static const rclcpp::Logger LOGGER = rclcpp::get_logger("mtc_tutorial");
namespace mtc = moveit::task_constructor;

class MTCTaskNode {
 public:
  MTCTaskNode(const rclcpp::NodeOptions& options) : node_{std::make_shared<rclcpp::Node>("mtc_node", options)} {}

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

  void doTask() {
    task_ = createTask();
    try {
      task_.init();
    } catch (mtc::InitStageException& e) {
      RCLCPP_ERROR_STREAM(LOGGER, e);
      return;
    }

    if (!task_.plan(5)) {
      RCLCPP_ERROR(LOGGER, "Task planning failed!");
      return;
    }

    //  Verifica se há soluções antes de aceder à memória
    if (!task_.solutions().empty()) {
      task_.introspection().publishSolution(*task_.solutions().front());
      auto result = task_.execute(*task_.solutions().front());
      if (result.val != moveit_msgs::msg::MoveItErrorCodes::SUCCESS) {
        RCLCPP_ERROR(LOGGER, "Task execution failed");
      }
    } else {
      RCLCPP_ERROR(LOGGER, "No solutions found to execute.");
    }
  }

 private:
  mtc::Task createTask() {
    mtc::Task task;
    task.stages()->setName("B26 Pick and Place");
    task.loadRobotModel(node_);

    const auto& arm_group_name = "arm";
    const auto& hand_group_name = "gripper";
    const auto& hand_frame = "wrist_pan_link";  // O frame de referência da garra

    task.setProperty("group", arm_group_name);
    task.setProperty("eef", hand_group_name);
    task.setProperty("ik_frame", hand_frame);

    mtc::Stage* current_state_ptr = nullptr;
    auto stage_state_current = std::make_unique<mtc::stages::CurrentState>("current");
    current_state_ptr = stage_state_current.get();
    task.add(std::move(stage_state_current));

    auto sampling_planner = std::make_shared<mtc::solvers::PipelinePlanner>(node_);
    auto interpolation_planner = std::make_shared<mtc::solvers::JointInterpolationPlanner>();
    auto cartesian_planner = std::make_shared<mtc::solvers::CartesianPath>();
    cartesian_planner->setMaxVelocityScalingFactor(1.0);
    cartesian_planner->setMaxAccelerationScalingFactor(1.0);
    cartesian_planner->setStepSize(.005);

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("go to initial home", interpolation_planner);
      stage->setGroup(arm_group_name);
      stage->setGoal("home");
      task.add(std::move(stage));
    }

    // Abrir a Garra
    auto stage_open_hand = std::make_unique<mtc::stages::MoveTo>("open hand", interpolation_planner);
    stage_open_hand->setGroup(hand_group_name);
    stage_open_hand->setGoal("open");
    task.add(std::move(stage_open_hand));

    // Conectar ao objeto
    auto stage_move_to_pick = std::make_unique<mtc::stages::Connect>("move to pick", mtc::stages::Connect::GroupPlannerVector{{arm_group_name, sampling_planner}});
    stage_move_to_pick->setTimeout(5.0);
    stage_move_to_pick->properties().configureInitFrom(mtc::Stage::PARENT);
    task.add(std::move(stage_move_to_pick));

    // Container de Captura
    auto grasp = std::make_unique<mtc::SerialContainer>("pick object");
    task.properties().exposeTo(grasp->properties(), {"eef", "group", "ik_frame"});
    grasp->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group", "ik_frame"});

    // Aproximação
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

    // Gerar Pose de Grasp
    {
      auto stage = std::make_unique<mtc::stages::GenerateGraspPose>("generate grasp pose");
      stage->properties().configureInitFrom(mtc::Stage::PARENT);
      stage->setPreGraspPose("open");
      stage->setObject("object");
      stage->setAngleDelta(M_PI / 12);
      stage->setMonitoredStage(current_state_ptr);

      Eigen::Isometry3d grasp_frame_transform = Eigen::Isometry3d::Identity();

      // Rotaciona a garra para ficar horizontal
      Eigen::AngleAxisd rot1(-M_PI / 2, Eigen::Vector3d::UnitY());
      Eigen::AngleAxisd rot2(M_PI / 2, Eigen::Vector3d::UnitZ());

      grasp_frame_transform.linear() = (rot2 * rot1).toRotationMatrix();

      grasp_frame_transform.translation().z() = 0.10;

      auto wrapper = std::make_unique<mtc::stages::ComputeIK>("grasp pose IK", std::move(stage));
      wrapper->setMaxIKSolutions(200);  // N max de solucoes
      wrapper->setMinSolutionDistance(1.0);
      wrapper->setIKFrame(grasp_frame_transform, hand_frame);
      wrapper->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group"});
      wrapper->properties().configureInitFrom(mtc::Stage::INTERFACE, {"target_pose"});
      grasp->insert(std::move(wrapper));
    }

    // Permitir Colisão
    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("allow collision");
      stage->allowCollisions("object", std::vector<std::string>{"left_gripper_link", "right_gripper_link", "left_finger_link", "right_finger_link", "wrist_pan_link"}, true);
      grasp->insert(std::move(stage));
    }

    // Fechar e Anexar
    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("close hand", interpolation_planner);
      stage->setGroup(hand_group_name);
      stage->setGoal("close");
      grasp->insert(std::move(stage));
    }

    mtc::Stage* attach_object_stage_ptr = nullptr;
    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("attach object");
      stage->attachObject("object", hand_frame);
      attach_object_stage_ptr = stage.get();
      grasp->insert(std::move(stage));
    }

    {
      auto stage = std::make_unique<mtc::stages::MoveRelative>("lift object", cartesian_planner);
      // Herda as propriedades do grupo de planejamento (arm)
      stage->properties().configureInitFrom(mtc::Stage::PARENT, {"group"});
      // LIMITAÇÃO DE DISTÂNCIA: O robô vai subir entre 5cm e 10cm
      stage->setMinMaxDistance(0.05, 0.2);
      // Define que o ponto de referência para esse movimento é a garra
      stage->setIKFrame(hand_frame);
      stage->properties().set("marker_ns", "lift_object");
      geometry_msgs::msg::Vector3Stamped vec;
      vec.header.frame_id = "base_arm";
      vec.vector.z = 1.0;
      stage->setDirection(vec);

      // Insere dentro do container
      grasp->insert(std::move(stage));
    }

    task.add(std::move(grasp));

    // Voltar Home
    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("return home", interpolation_planner);
      stage->setGroup(arm_group_name);
      stage->setGoal("home");
      task.add(std::move(stage));
    }

    // INÍCIO DO PLACE

    // Conectar o Pick ao Place
    {
      auto stage = std::make_unique<mtc::stages::Connect>("move to place", mtc::stages::Connect::GroupPlannerVector{{arm_group_name, sampling_planner}});
      stage->setTimeout(5.0);
      stage->properties().configureInitFrom(mtc::Stage::PARENT);
      task.add(std::move(stage));
    }

    // Container Serial para o Place
    auto place = std::make_unique<mtc::SerialContainer>("place object");
    task.properties().exposeTo(place->properties(), {"eef", "group", "ik_frame"});
    place->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group", "ik_frame"});

    //  Gerar a Pose de Colocação
    {
      auto stage = std::make_unique<mtc::stages::GeneratePlacePose>("generate place pose");
      stage->properties().configureInitFrom(mtc::Stage::PARENT);
      stage->properties().set("marker_ns", "place_pose");
      stage->setObject("object");

      // Definir onde o objeto deve aterrissar
      geometry_msgs::msg::PoseStamped target_pose_msg;
      target_pose_msg.header.frame_id = "base_arm";
      target_pose_msg.pose.position.x = -0.4;
      target_pose_msg.pose.position.y = -0.3;
      target_pose_msg.pose.position.z = 0.15;
      target_pose_msg.pose.orientation.w = 1.0;
      stage->setPose(target_pose_msg);

      // Informa ao MTC qual estágio anexou o objeto
      stage->setMonitoredStage(attach_object_stage_ptr);

      // Calcular IK para o Place
      auto wrapper = std::make_unique<mtc::stages::ComputeIK>("place pose IK", std::move(stage));
      wrapper->setMaxIKSolutions(200);
      wrapper->setMinSolutionDistance(1.0);

      Eigen::Isometry3d place_frame_transform = Eigen::Isometry3d::Identity();
      Eigen::AngleAxisd rot1(-M_PI / 2, Eigen::Vector3d::UnitY());
      Eigen::AngleAxisd rot2(M_PI / 2, Eigen::Vector3d::UnitZ());

      place_frame_transform.linear() = (rot2 * rot1).toRotationMatrix();
      place_frame_transform.translation().z() = 0.10;

      wrapper->properties().configureInitFrom(mtc::Stage::PARENT, {"eef", "group"});
      wrapper->properties().configureInitFrom(mtc::Stage::INTERFACE, {"target_pose"});
      wrapper->setIKFrame(place_frame_transform, hand_frame);
      place->insert(std::move(wrapper));
    }

    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("allow collision place");
      stage->allowCollisions("object", "table2", true);  // Permite que o objeto toque a mesa
      place->insert(std::move(stage));
    }
    // Abrir a mão para soltar
    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("open hand", interpolation_planner);
      stage->setGroup(hand_group_name);
      stage->setGoal("open");
      place->insert(std::move(stage));
    }

    // Desanexar o objeto
    {
      auto stage = std::make_unique<mtc::stages::ModifyPlanningScene>("detach object");
      stage->detachObject("object", hand_frame);
      place->insert(std::move(stage));
    }

    // Recuar após soltar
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

    // Adicionar o container de Place Task
    task.add(std::move(place));

    // FIM DO PLACE

    {
      auto stage = std::make_unique<mtc::stages::MoveTo>("return home final", interpolation_planner);
      stage->setGroup(arm_group_name);
      stage->setGoal("home");
      task.add(std::move(stage));
    }

    return task;
  }

  mtc::Task task_;
  rclcpp::Node::SharedPtr node_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::NodeOptions options;
  options.automatically_declare_parameters_from_overrides(true);
  auto mtc_task_node = std::make_shared<MTCTaskNode>(options);
  rclcpp::executors::MultiThreadedExecutor executor;
  auto spin_thread = std::make_unique<std::thread>([&executor, &mtc_task_node]() {
    executor.add_node(mtc_task_node->getNodeBaseInterface());
    executor.spin();
  });
  mtc_task_node->setupPlanningScene();
  mtc_task_node->doTask();
  spin_thread->join();
  rclcpp::shutdown();
  return 0;
}