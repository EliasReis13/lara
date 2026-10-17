#include "hri_hw/neck_comms.hpp"

#include <iostream>

namespace hri_hardware {

NeckComms::NeckComms() { serial_fd_ = -1; }

NeckComms::~NeckComms() {}

bool NeckComms::connect(const std::string& port, int baudrate) {
  std::cout << "Connecting to " << port << " at baudrate " << baudrate << std::endl;

  serial_fd_ = 1;

  return true;
}

void NeckComms::disconnect() {
  std::cout << "Disconnecting neck controller..." << std::endl;
  serial_fd_ = -1;
}

bool NeckComms::is_connected() const { return serial_fd_ != -1; }

bool NeckComms::send_commands(const std::vector<double>& commands) {
  if (!is_connected()) {
    std::cerr << "Not connected!" << std::endl;
    return false;
  }

  std::cout << "Sending commands: ";
  for (double cmd : commands) {
    std::cout << cmd << " ";
  }
  std::cout << std::endl;

  return true;
}

std::vector<double> NeckComms::read_positions() {
  if (!is_connected()) {
    std::cerr << "Not connected!" << std::endl;
    return {};
  }

  return std::vector<double>{0.0};
}

}  // namespace hri_hardware