#ifndef NAVI_FIRMWARE__BILL_HARDWARE_INTERFACE_HPP_
#define NAVI_FIRMWARE__BILL_HARDWARE_INTERFACE_HPP_

#include <libserial/SerialPort.h>

#include <memory>
#include <string>
#include <vector>

#include "hardware_interface/handle.hpp"
#include "hardware_interface/hardware_info.hpp"
#include "hardware_interface/system_interface.hpp"
#include "hardware_interface/types/hardware_interface_return_values.hpp"
#include "rclcpp/macros.hpp"
#include "rclcpp/rclcpp.hpp"
#include "rclcpp_lifecycle/node_interfaces/lifecycle_node_interface.hpp"

namespace navi_firmware {
class BillHardwareInterface : public hardware_interface::SystemInterface {
 public:
  RCLCPP_SHARED_PTR_DEFINITIONS(BillHardwareInterface)

  hardware_interface::CallbackReturn on_init(const hardware_interface::HardwareInfo& info) override;

  hardware_interface::CallbackReturn on_configure(const rclcpp_lifecycle::State& previous_state) override;

  std::vector<hardware_interface::StateInterface> export_state_interfaces() override;

  std::vector<hardware_interface::CommandInterface> export_command_interfaces() override;

  hardware_interface::CallbackReturn on_activate(const rclcpp_lifecycle::State& previous_state) override;

  hardware_interface::CallbackReturn on_deactivate(const rclcpp_lifecycle::State& previous_state) override;

  hardware_interface::return_type read(const rclcpp::Time& time, const rclcpp::Duration& period) override;

  hardware_interface::return_type write(const rclcpp::Time& time, const rclcpp::Duration& period) override;

 private:
  // Objeto de comunicação serial
  LibSerial::SerialPort serial_conn_;

  // Configurações
  std::string port_name_;
  int baud_rate_;

  // Parâmetros do Robô
  double wheel_radius_;
  double loop_rate_;
  // Conversão PWM: rad/s -> PWM. Ex: Se Max Speed = 5.0 rad/s e Max PWM = 255 -> k = 255/5.0
  double pwm_conversion_factor_;
  double ticks_per_rev_;

  // Armazenamento de dados (Ordem: FL, FR, RL, RR)
  std::vector<double> hw_commands_;
  std::vector<double> hw_positions_;
  std::vector<double> hw_velocities_;

  // Variáveis auxiliares para cálculo de velocidade
  std::vector<long> last_ticks_;
  rclcpp::Time last_read_time_;
};

}  // namespace navi_firmware

#endif  // NAVI_FIRMWARE__BILL_HARDWARE_INTERFACE_HPP_