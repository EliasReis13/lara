#include "arm_hardware_interface/armb26_hardware_interface.hpp"

#include <algorithm>
#include <cmath>
#include <pluginlib/class_list_macros.hpp>
#include <regex>

#include "hardware_interface/types/hardware_interface_type_values.hpp"

// Valor que tenho que mandar para o firmware
// para que as juntas fiquem perfeitamente retas (posicao 0 do rviz)
const double JOINT_OFFSETS[8] = {
    120.0,  // J0 - Elevador
    100.0,  // J1 - Base/Giro
    106.0,  // J2 - Ombro (Junta dupla)
    209.0,  // J3 - Cotovelo (Junta dupla)
    112.0,  // J4 - Cotovelo Pan
    128.0,  // J5 - Pulso Tilt  ---- CORRIGIR
    140.0,  // J6 - Pulso Pan
    35.0    // J7 - Garra
};

const double JOINT_DIRECTIONS[8] = {
    1.0,   // J0 - Elevador
    1.0,   // J1 - Base/Giro
    -1.0,  // J2 - Ombro
    1.0,   // J3 - Cotovelo
    1.0,   // J4 - Cotovelo Pan
    -1.0,  // J5 - Pulso Tilt
    1.0,   // J6 - Pulso Pan
    -1.0   // J7 - Garra
};

constexpr double GRIPPER_MIN_POSITION = -M_PI / 2.0;
constexpr double GRIPPER_MAX_POSITION = 0.0;

namespace arm_hardware_interface {
hardware_interface::CallbackReturn ArmB26HardwareInterface::on_init(const hardware_interface::HardwareInfo &info) {
  if (hardware_interface::SystemInterface::on_init(info) != hardware_interface::CallbackReturn::SUCCESS) {
    return hardware_interface::CallbackReturn::ERROR;
  }

  port_name_ = info_.hardware_parameters["device"];
  hw_positions_.resize(info_.joints.size(), 0.0);
  hw_velocities_.resize(info_.joints.size(), 0.0);
  hw_commands_.resize(info_.joints.size(), 0.0);

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn ArmB26HardwareInterface::on_activate(const rclcpp_lifecycle::State &) {
  RCLCPP_INFO(rclcpp::get_logger("ArmB26HardwareInterface"), "Ativando: Spawn na Pose Home (Base p/ Direita)...");

  try {
    serial_port_.Open(port_name_);
    serial_port_.SetBaudRate(LibSerial::BaudRate::BAUD_115200);
    serial_port_.FlushIOBuffers();
    RCLCPP_INFO(rclcpp::get_logger("ArmB26HardwareInterface"), "Porta serial do braço aberta: %s", port_name_.c_str());
  } catch (...) {
    // Porta não disponível — continua sem hardware físico do braço.
    // Retornar ERROR aqui derruba o ros2_control_node inteiro (terminate()).
    // Retornamos SUCCESS para não matar os outros hardware interfaces (navegação).
    RCLCPP_WARN(rclcpp::get_logger("ArmB26HardwareInterface"), "Falha ao abrir porta serial do braço '%s'. Braço desabilitado, navegação continua.", port_name_.c_str());
  }

  last_cmds_.assign(8, -999.0);
  last_send_time_ = rclcpp::Time(0, 0, RCL_STEADY_TIME);

  // POSIÇÃO REAL DO FIRMWARE NO BOOT (espelho do setup() do .ino)
  // Motor → graus → conversão: rad = (graus - offset) / (direction * 57.29)
  hw_positions_[0] = 0.0;     // Elevador  : 120° → (120-120)/(1*57.29) = 0.0 rad
  hw_positions_[1] = 1.5707;  // Base      : 190° → (190-100)/(1*57.29) = +1.57 rad ("home left")
  hw_positions_[2] = 0.0;     // Ombro     : 106° → (106-106)/(-1*57.29) = 0.0 rad
  hw_positions_[3] = -2.60;   // Cotovelo  : 58.85° → lido via motor 4, direção +1
  hw_positions_[4] = 0.0;     // Cotovelo Pan: 112° → 0.0 rad
  hw_positions_[5] = 1.88;    // Pulso Tilt: 28° → (28-128)/(-1*57.29) = +1.74 rad ≈ 1.88
  hw_positions_[6] = 0.0;     // Pulso Pan : 140° → 0.0 rad
  hw_positions_[7] = 0.0;     // Garra: firmware boota com motors[9].move(35.0) → offset 35° → (35-35)/(-1*57.29) = 0.0 rad

  for (size_t i = 0; i < 8; i++) {
    hw_commands_[i] = hw_positions_[i];
  }

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn ArmB26HardwareInterface::on_deactivate(const rclcpp_lifecycle::State &) {
  RCLCPP_INFO(rclcpp::get_logger("ArmB26HardwareInterface"), "Desativando hardware...");
  if (serial_port_.IsOpen()) serial_port_.Close();
  return hardware_interface::CallbackReturn::SUCCESS;
}

std::vector<hardware_interface::StateInterface> ArmB26HardwareInterface::export_state_interfaces() {
  std::vector<hardware_interface::StateInterface> state_interfaces;
  for (uint i = 0; i < info_.joints.size(); i++) {
    state_interfaces.emplace_back(hardware_interface::StateInterface(info_.joints[i].name, hardware_interface::HW_IF_POSITION, &hw_positions_[i]));
  }
  return state_interfaces;
}

std::vector<hardware_interface::CommandInterface> ArmB26HardwareInterface::export_command_interfaces() {
  std::vector<hardware_interface::CommandInterface> command_interfaces;
  for (uint i = 0; i < info_.joints.size(); i++) {
    command_interfaces.emplace_back(hardware_interface::CommandInterface(info_.joints[i].name, hardware_interface::HW_IF_POSITION, &hw_commands_[i]));
  }
  return command_interfaces;
}

hardware_interface::return_type ArmB26HardwareInterface::read(const rclcpp::Time &, const rclcpp::Duration &) {
  if (!serial_port_.IsOpen()) return hardware_interface::return_type::OK;  // braço desabilitado

  hw_commands_[7] = std::clamp(hw_commands_[7], GRIPPER_MIN_POSITION, GRIPPER_MAX_POSITION);
  for (size_t i = 0; i < 8; i++) {
    double erro = hw_commands_[i] - hw_positions_[i];
    hw_positions_[i] += erro * 0.1;
  }
  hw_positions_[7] = std::clamp(hw_positions_[7], GRIPPER_MIN_POSITION, GRIPPER_MAX_POSITION);
  return hardware_interface::return_type::OK;
}

hardware_interface::return_type ArmB26HardwareInterface::write(const rclcpp::Time &time, const rclcpp::Duration &) {
  if (!serial_port_.IsOpen()) return hardware_interface::return_type::OK;  // braço desabilitado

  // Sincroniza o relógio no primeiro ciclo
  if (last_send_time_.nanoseconds() == 0) last_send_time_ = time;

  bool mudou = false;
  for (size_t i = 0; i < 8; i++) {
    // Tolerância de 0.001 radianos para ignorar ruído numérico do MoveIt
    if (std::abs(hw_commands_[i] - last_cmds_[i]) > 0.001) {
      mudou = true;
      break;
    }
  }

  // SÓ ENVIA SE MUDOU. Removido o envio forçado a cada 1 segundo.
  if (mudou && (time.seconds() - last_send_time_.seconds()) >= 0.06) {
    last_send_time_ = time;
    last_cmds_ = hw_commands_;
    hw_commands_[7] = std::clamp(hw_commands_[7], GRIPPER_MIN_POSITION, GRIPPER_MAX_POSITION);
    last_cmds_[7] = hw_commands_[7];

    std::string cmd = "P ";
    for (size_t i = 0; i < 8; i++) {
      double unit_val = (i == 0) ? JOINT_OFFSETS[i] + (hw_commands_[i] * JOINT_DIRECTIONS[i] * (480.0 / 0.50)) : JOINT_OFFSETS[i] + (hw_commands_[i] * JOINT_DIRECTIONS[i] * (180.0 / M_PI));

      unit_val = std::max(0.0, std::min(240.0, unit_val));
      cmd += std::to_string(unit_val) + (i == 7 ? "" : " ");
    }
    cmd += "\n";

    try {
      serial_port_.Write(cmd);
      serial_port_.DrainWriteBuffer();
      // Opcional:  debug
      // RCLCPP_INFO(rclcpp::get_logger("ArmB26HardwareInterface"), "Enviado: %s", cmd.c_str());
    } catch (...) {
    }
  }
  return hardware_interface::return_type::OK;
}
}  // namespace arm_hardware_interface

PLUGINLIB_EXPORT_CLASS(arm_hardware_interface::ArmB26HardwareInterface, hardware_interface::SystemInterface)