#ifndef ARMB26_HARDWARE_INTERFACE_HPP_
#define ARMB26_HARDWARE_INTERFACE_HPP_

#include <libserial/SerialPort.h>

#include <string>
#include <vector>

#include "hardware_interface/system_interface.hpp"
#include "hardware_interface/types/hardware_interface_return_values.hpp"
#include "rclcpp/rclcpp.hpp"
#include "rclcpp_lifecycle/state.hpp"

namespace arm_hardware_interface {
class ArmB26HardwareInterface : public hardware_interface::SystemInterface {
 public:
  hardware_interface::CallbackReturn on_init(const hardware_interface::HardwareInfo& info) override;
  hardware_interface::CallbackReturn on_activate(const rclcpp_lifecycle::State& previous_state) override;
  hardware_interface::CallbackReturn on_deactivate(const rclcpp_lifecycle::State& previous_state) override;
  std::vector<hardware_interface::StateInterface> export_state_interfaces() override;
  std::vector<hardware_interface::CommandInterface> export_command_interfaces() override;
  hardware_interface::return_type read(const rclcpp::Time& time, const rclcpp::Duration& period) override;
  hardware_interface::return_type write(const rclcpp::Time& time, const rclcpp::Duration& period) override;

 private:
  LibSerial::SerialPort serial_port_;
  std::string port_name_;
  int baud_rate_;

  std::vector<double> hw_commands_;
  std::vector<double> hw_positions_;
  std::vector<double> hw_velocities_;

  std::vector<double> last_cmds_;
  rclcpp::Time last_send_time_ = rclcpp::Time(0, 0, RCL_STEADY_TIME);
};
}  // namespace arm_hardware_interface

#endif