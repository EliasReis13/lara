#ifndef CAM_HARDWARE_INTERFACE_CAM_SYSTEM_HPP_
#define CAM_HARDWARE_INTERFACE_CAM_SYSTEM_HPP_

#include <libserial/SerialPort.h>

#include <string>
#include <vector>

#include "hardware_interface/system_interface.hpp"
#include "rclcpp/rclcpp.hpp"

namespace cam_hardware_interface {
class CamSystemHardware : public hardware_interface::SystemInterface {
 public:
  hardware_interface::CallbackReturn on_init(const hardware_interface::HardwareInfo& info) override;
  std::vector<hardware_interface::StateInterface> export_state_interfaces() override;
  std::vector<hardware_interface::CommandInterface> export_command_interfaces() override;
  hardware_interface::return_type read(const rclcpp::Time& time, const rclcpp::Duration& period) override;
  hardware_interface::return_type write(const rclcpp::Time& time, const rclcpp::Duration& period) override;

 private:
  std::vector<double> hw_commands_;
  std::vector<double> hw_states_;
  LibSerial::SerialPort serial_port_;
};
}  // namespace cam_hardware_interface
#endif