#include "cam_hardware_interface/cam_system.hpp"

#include "hardware_interface/types/hardware_interface_type_values.hpp"
#include "pluginlib/class_list_macros.hpp"
#include "rclcpp/rclcpp.hpp"

namespace cam_hardware_interface {

hardware_interface::CallbackReturn CamSystemHardware::on_init(const hardware_interface::HardwareInfo &info) {
  if (hardware_interface::SystemInterface::on_init(info) != CallbackReturn::SUCCESS) {
    return CallbackReturn::ERROR;
  }

  hw_states_.resize(info_.joints.size(), 0.0);
  hw_commands_.resize(info_.joints.size(), 0.0);

  // Lendo configurações do URDF
  std::string device = info_.hardware_parameters["device"];
  int baud_rate = std::stoi(info_.hardware_parameters["baud_rate"]);

  // Tentando abrir a porta Serial
  try {
    serial_port_.Open(device);

    // Configurando o Baud Rate baseado no URDF
    if (baud_rate == 115200) {
      serial_port_.SetBaudRate(LibSerial::BaudRate::BAUD_115200);
    } else {
      serial_port_.SetBaudRate(LibSerial::BaudRate::BAUD_9600);  // fallback
    }

    RCLCPP_INFO(rclcpp::get_logger("CamSystemHardware"), "Porta serial %s aberta com sucesso!", device.c_str());
  } catch (const std::exception &e) {
    RCLCPP_ERROR(rclcpp::get_logger("CamSystemHardware"), "Falha ao abrir a porta serial %s: %s", device.c_str(), e.what());
    return CallbackReturn::ERROR;
  }

  return CallbackReturn::SUCCESS;
}

std::vector<hardware_interface::StateInterface> CamSystemHardware::export_state_interfaces() {
  std::vector<hardware_interface::StateInterface> state_interfaces;
  for (size_t i = 0; i < info_.joints.size(); i++) {
    state_interfaces.emplace_back(hardware_interface::StateInterface(info_.joints[i].name, hardware_interface::HW_IF_POSITION, &hw_states_[i]));
  }
  return state_interfaces;
}

std::vector<hardware_interface::CommandInterface> CamSystemHardware::export_command_interfaces() {
  std::vector<hardware_interface::CommandInterface> command_interfaces;
  for (size_t i = 0; i < info_.joints.size(); i++) {
    command_interfaces.emplace_back(hardware_interface::CommandInterface(info_.joints[i].name, hardware_interface::HW_IF_POSITION, &hw_commands_[i]));
  }
  return command_interfaces;
}

hardware_interface::return_type CamSystemHardware::read(const rclcpp::Time &, const rclcpp::Duration &) {
  // Como os servos padrão não têm feedback de posição, assumimos que eles chegaram onde mandamos.
  for (size_t i = 0; i < hw_states_.size(); i++) {
    hw_states_[i] = hw_commands_[i];
  }
  return hardware_interface::return_type::OK;
}

hardware_interface::return_type CamSystemHardware::write(const rclcpp::Time &, const rclcpp::Duration &) {
  // Converte os comandos (radianos) para graus centrados em 90
  int p = static_cast<int>((hw_commands_[0] * 180.0 / M_PI) + 90);
  int g = 90;
  int i = 90;

  char buffer[64];
  snprintf(buffer, sizeof(buffer), "%d,%d,%d\n", p, g, i);

  // Escreve na porta serial
  if (serial_port_.IsOpen()) {
    try {
      serial_port_.Write(buffer);
    } catch (const std::exception &e) {
      rclcpp::Clock steady_clock(RCL_STEADY_TIME);
      RCLCPP_ERROR_THROTTLE(rclcpp::get_logger("CamSystemHardware"), steady_clock, 1000, "Erro ao escrever na serial: %s", e.what());
    }
  } else {
    rclcpp::Clock steady_clock(RCL_STEADY_TIME);
    RCLCPP_ERROR_THROTTLE(rclcpp::get_logger("CamSystemHardware"), steady_clock, 1000, "Porta serial não está aberta!");
  }

  return hardware_interface::return_type::OK;
}
}  // namespace cam_hardware_interface

PLUGINLIB_EXPORT_CLASS(cam_hardware_interface::CamSystemHardware, hardware_interface::SystemInterface)