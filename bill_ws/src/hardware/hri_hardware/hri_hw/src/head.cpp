#include "hri_hw/head.hpp"

#include <iostream>

namespace hri_hardware {

hardware_interface::CallbackReturn HeadHardware::on_init(const hardware_interface::HardwareInfo &info) {
  info_ = info;

  if (info_.joints.empty()) {
    std::cerr << "No joints found!" << std::endl;
    return hardware_interface::CallbackReturn::ERROR;
  }

  size_t n = info_.joints.size();

  hw_positions_.resize(n, 0.0);
  hw_velocities_.resize(n, 0.0);
  hw_efforts_.resize(n, 0.0);
  hw_commands_.resize(n, 0.0);

  std::cout << "Initialized with " << n << " joints." << std::endl;

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn HeadHardware::on_configure(const rclcpp_lifecycle::State &) {
  std::cout << "Configuring hardware..." << std::endl;

  if (!neck_comms_.connect("/dev/ttyUSB3", 115200)) {
    std::cerr << "Failed to connect to hardware!" << std::endl;
    return hardware_interface::CallbackReturn::ERROR;
  }

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn HeadHardware::on_activate(const rclcpp_lifecycle::State &) {
  std::cout << "Activating hardware..." << std::endl;

  for (size_t i = 0; i < hw_commands_.size(); i++) {
    hw_commands_[i] = hw_positions_[i];
  }

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn HeadHardware::on_deactivate(const rclcpp_lifecycle::State &) {
  std::cout << "Deactivating hardware..." << std::endl;

  neck_comms_.disconnect();

  return hardware_interface::CallbackReturn::SUCCESS;
}

std::vector<hardware_interface::StateInterface> HeadHardware::export_state_interfaces() {
  std::vector<hardware_interface::StateInterface> state_interfaces;

  for (size_t i = 0; i < info_.joints.size(); i++) {
    state_interfaces.emplace_back(info_.joints[i].name, "position", &hw_positions_[i]);

    state_interfaces.emplace_back(info_.joints[i].name, "velocity", &hw_velocities_[i]);

    state_interfaces.emplace_back(info_.joints[i].name, "effort", &hw_efforts_[i]);
  }

  return state_interfaces;
}

std::vector<hardware_interface::CommandInterface> HeadHardware::export_command_interfaces() {
  std::vector<hardware_interface::CommandInterface> command_interfaces;

  for (size_t i = 0; i < info_.joints.size(); i++) {
    command_interfaces.emplace_back(info_.joints[i].name, "position", &hw_commands_[i]);
  }

  return command_interfaces;
}

hardware_interface::return_type HeadHardware::read(const rclcpp::Time &, const rclcpp::Duration &) {
  auto positions = neck_comms_.read_positions();

  if (positions.size() != hw_positions_.size()) {
    std::cerr << "Size mismatch in read()" << std::endl;
    return hardware_interface::return_type::ERROR;
  }

  for (size_t i = 0; i < positions.size(); i++) {
    hw_positions_[i] = positions[i];
  }

  return hardware_interface::return_type::OK;
}

hardware_interface::return_type HeadHardware::write(const rclcpp::Time &, const rclcpp::Duration &) {
  if (!neck_comms_.send_commands(hw_commands_)) {
    std::cerr << "Failed to send commands!" << std::endl;
    return hardware_interface::return_type::ERROR;
  }

  return hardware_interface::return_type::OK;
}

}  // namespace hri_hardware