#ifndef HRI_HW__NECK_COMMS_HPP_
#define HRI_HW__NECK_COMMS_HPP_

#include <string>
#include <vector>

namespace hri_hardware {

class NeckComms {
 public:
  NeckComms();
  ~NeckComms();

  bool connect(const std::string& port, int baudrate);
  void disconnect();
  bool is_connected() const;

  bool send_commands(const std::vector<double>& commands);

  std::vector<double> read_positions();

 private:
  int serial_fd_;

  bool configure_port(int baudrate);
  int baudrate_to_flag(int baudrate);
};

}  // namespace hri_hardware

#endif