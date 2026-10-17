#include "navi_firmware/bill_hardware_interface.hpp"

#include <chrono>
#include <cmath>
#include <iomanip>
#include <limits>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

#include "hardware_interface/types/hardware_interface_type_values.hpp"
#include "rclcpp/rclcpp.hpp"

namespace navi_firmware {

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
hardware_interface::CallbackReturn BillHardwareInterface::on_init(const hardware_interface::HardwareInfo &info) {
  if (hardware_interface::SystemInterface::on_init(info) != hardware_interface::CallbackReturn::SUCCESS) {
    return hardware_interface::CallbackReturn::ERROR;
  }
#pragma GCC diagnostic pop

  // Carregar parâmetros do URDF (ros2_control tag)
  // Valores padrão caso não estejam definidos
  port_name_ = info_.hardware_parameters.count("device") ? info_.hardware_parameters.at("device") : "/dev/ttyUSB0";
  baud_rate_ = info_.hardware_parameters.count("baud_rate") ? std::stoi(info_.hardware_parameters.at("baud_rate")) : 115200;

  // Parâmetros físicos cruciais
  // TODO: ajustar estes valores conforme a calibração real dos motores/encoders
  wheel_radius_ = 0.075;
  loop_rate_ = 50.0;

  // Exemplo: Motor 300 RPM ~= 31.4 rad/s. Se 31.4 rad/s = 255 PWM -> Fator = 8.1
  // Se o robô for mais lento, ajuste aqui.
  pwm_conversion_factor_ = 130.0;  // TODO: AJUSTE ESTE VALOR: PWM = vel_rads * fator
  ticks_per_rev_ = 375.0;          // TODO: AJUSTE ESTE VALOR: Ticks por volta da roda (gear ratio * encoder ppr * 4)

  // Inicializar vetores para 4 rodas (FL, FR, RL, RR)
  hw_commands_.resize(4, 0.0);
  hw_positions_.resize(4, 0.0);
  hw_velocities_.resize(4, 0.0);
  last_ticks_.resize(4, 0);

  for (const hardware_interface::ComponentInfo &joint : info_.joints) {
    if (joint.command_interfaces.size() != 1) {
      RCLCPP_FATAL(rclcpp::get_logger("BillHardwareInterface"), "A junta '%s' tem %zu interfaces de comando. Esperado 1.", joint.name.c_str(), joint.command_interfaces.size());
      return hardware_interface::CallbackReturn::ERROR;
    }

    if (joint.command_interfaces[0].name != hardware_interface::HW_IF_VELOCITY) {
      RCLCPP_FATAL(rclcpp::get_logger("BillHardwareInterface"), "A junta '%s' tem interface de comando %s. Esperado %s.", joint.name.c_str(), joint.command_interfaces[0].name.c_str(),
                   hardware_interface::HW_IF_VELOCITY);
      return hardware_interface::CallbackReturn::ERROR;
    }

    if (joint.state_interfaces.size() != 2) {
      RCLCPP_FATAL(rclcpp::get_logger("BillHardwareInterface"), "A junta '%s' tem %zu interfaces de estado. Esperado 2.", joint.name.c_str(), joint.state_interfaces.size());
      return hardware_interface::CallbackReturn::ERROR;
    }
  }

  return hardware_interface::CallbackReturn::SUCCESS;
}

std::vector<hardware_interface::StateInterface> BillHardwareInterface::export_state_interfaces() {
  std::vector<hardware_interface::StateInterface> state_interfaces;

  // A ordem DEVE corresponder à ordem das juntas no controllers.yaml e URDF
  // Normalmente: FL, FR, RL, RR
  for (auto i = 0u; i < info_.joints.size(); i++) {
    state_interfaces.emplace_back(hardware_interface::StateInterface(info_.joints[i].name, hardware_interface::HW_IF_POSITION, &hw_positions_[i]));
    state_interfaces.emplace_back(hardware_interface::StateInterface(info_.joints[i].name, hardware_interface::HW_IF_VELOCITY, &hw_velocities_[i]));
  }

  return state_interfaces;
}

std::vector<hardware_interface::CommandInterface> BillHardwareInterface::export_command_interfaces() {
  std::vector<hardware_interface::CommandInterface> command_interfaces;

  for (auto i = 0u; i < info_.joints.size(); i++) {
    command_interfaces.emplace_back(hardware_interface::CommandInterface(info_.joints[i].name, hardware_interface::HW_IF_VELOCITY, &hw_commands_[i]));
  }

  return command_interfaces;
}

hardware_interface::CallbackReturn BillHardwareInterface::on_configure(const rclcpp_lifecycle::State & /*previous_state*/) {
  RCLCPP_INFO(rclcpp::get_logger("BillHardwareInterface"), "Configurando serial na porta %s...", port_name_.c_str());

  try {
    serial_conn_.Open(port_name_);
    serial_conn_.SetBaudRate(LibSerial::BaudRate::BAUD_115200);
    serial_conn_.SetCharacterSize(LibSerial::CharacterSize::CHAR_SIZE_8);
    serial_conn_.SetStopBits(LibSerial::StopBits::STOP_BITS_1);
    serial_conn_.SetParity(LibSerial::Parity::PARITY_NONE);
    serial_conn_.SetFlowControl(LibSerial::FlowControl::FLOW_CONTROL_NONE);
  } catch (const LibSerial::OpenFailed &) {
    RCLCPP_ERROR(rclcpp::get_logger("BillHardwareInterface"), "Falha ao abrir a porta serial %s.", port_name_.c_str());
    return hardware_interface::CallbackReturn::ERROR;
  }

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn BillHardwareInterface::on_activate(const rclcpp_lifecycle::State & /*previous_state*/) {
  RCLCPP_INFO(rclcpp::get_logger("BillHardwareInterface"), "Ativando hardware...");

  // Enviar comando zero para segurança
  std::string cmd = "m 0 0 0 0\n";
  serial_conn_.Write(cmd);

  // Reiniciar leituras
  last_read_time_ = rclcpp::Clock().now();

  // Limpar buffer de entrada
  serial_conn_.FlushInputBuffer();

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn BillHardwareInterface::on_deactivate(const rclcpp_lifecycle::State & /*previous_state*/) {
  RCLCPP_INFO(rclcpp::get_logger("BillHardwareInterface"), "Desativando hardware...");

  // Parar o robô
  std::string cmd = "m 0 0 0 0\n";
  serial_conn_.Write(cmd);
  serial_conn_.Close();

  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::return_type BillHardwareInterface::read(const rclcpp::Time & /*time*/, const rclcpp::Duration & /*period*/) {
  if (!serial_conn_.IsOpen()) {
    return hardware_interface::return_type::ERROR;
  }

  // 1. Enviar comando de leitura
  serial_conn_.Write("e\n");

  std::string response;
  try {
    // Ler resposta até nova linha. Formato esperado: "e <TICK_FL> <TICK_FR> <TICK_RL> <TICK_RR> <MICROS>"
    serial_conn_.ReadLine(response, '\n', 5);  // Timeout 25ms
  } catch (const LibSerial::ReadTimeout &) {
    RCLCPP_WARN(rclcpp::get_logger("BillHardwareInterface"), "Timeout na leitura serial.");
    return hardware_interface::return_type::OK;  // Não falhar, apenas ignorar ciclo
  }

  // 2. Parsear a resposta
  std::stringstream ss(response);
  std::string header;
  ss >> header;

  if (header == "e") {
    long ticks[4];
    unsigned long arduino_micros;
    ss >> ticks[0] >> ticks[1] >> ticks[2] >> ticks[3] >> arduino_micros;

    // Calcular dt (tempo desde a última leitura no PC)
    rclcpp::Time current_time = rclcpp::Clock().now();
    double dt = (current_time - last_read_time_).seconds();

    // Proteção contra divisão por zero ou dt muito pequeno
    if (dt < 0.0001) return hardware_interface::return_type::OK;

    for (int i = 0; i < 4; i++) {
      // Converter Ticks para Radianos
      // Posição (rad) = (ticks / ticks_por_volta) * 2PI
      double position_rad = (static_cast<double>(ticks[i]) / ticks_per_rev_) * 2.0 * M_PI;

      // Calcular Velocidade (rad/s) = DeltaPos / DeltaTempo
      double delta_pos = position_rad - hw_positions_[i];
      double velocity_rad_s = delta_pos / dt;

      // Filtro simples de velocidade (média móvel pode ser adicionada aqui se necessário)
      hw_positions_[i] = position_rad;
      hw_velocities_[i] = velocity_rad_s;

      last_ticks_[i] = ticks[i];
    }

    last_read_time_ = current_time;
  }

  return hardware_interface::return_type::OK;
}

hardware_interface::return_type BillHardwareInterface::write(const rclcpp::Time & /*time*/, const rclcpp::Duration & /*period*/) {
  if (!serial_conn_.IsOpen()) {
    return hardware_interface::return_type::ERROR;
  }

  // Enviar velocidades em rad/s diretamente para o Arduino
  // O PID no firmware cuida da conversão rad/s -> PWM
  // Protocolo: "v <VEL_FL> <VEL_FR> <VEL_RL> <VEL_RR>\n"

  std::stringstream ss;
  ss << "v";

  for (int i = 0; i < 4; i++) {
    double vel_cmd = hw_commands_[i];

    // Zona morta: velocidades muito pequenas são tratadas como zero
    if (std::abs(vel_cmd) < 0.001) {
      vel_cmd = 0.0;
    }

    ss << " " << std::fixed << std::setprecision(3) << vel_cmd;
  }
  ss << "\n";

  try {
    serial_conn_.Write(ss.str());
  } catch (const std::exception &e) {
    RCLCPP_WARN(rclcpp::get_logger("BillHardwareInterface"), "Timeout na escrita serial.");
  }

  return hardware_interface::return_type::OK;
}

}  // namespace navi_firmware

#include "pluginlib/class_list_macros.hpp"
PLUGINLIB_EXPORT_CLASS(navi_firmware::BillHardwareInterface, hardware_interface::SystemInterface)