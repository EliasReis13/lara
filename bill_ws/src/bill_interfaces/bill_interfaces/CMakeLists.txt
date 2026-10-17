cmake_minimum_required(VERSION 3.8)
project(bill_interfaces)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
# uncomment the following section in order to fill in
# further dependencies manually.
find_package(rosidl_default_generators REQUIRED)

find_package(sensor_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "srv/RecognizeFacesSrv.srv"
  "srv/RegisterFaceSrv.srv"
  "srv/ExecuteSpinSrv.srv"
  "srv/SpeakSrv.srv"
  "srv/HearSrv.srv"
  "srv/RecognizeObjectSrv.srv"
  "srv/ObjectPositionSrv.srv"
  "srv/ExecuteTrajectorySrv.srv"
  "srv/GoToLocationSrv.srv"
  "msg/Object.msg"
  "srv/FollowPersonSrv.srv"
  "srv/RecognizePoseSrv.srv"
  "srv/RecognizeDemographicsSrv.srv"
  "srv/GoToPersonSrv.srv"
  "srv/RecognizeRelativePositionSrv.srv"
  "msg/BoundingBox.msg"

  "srv/SetMotorPositionSrv.srv"
  DEPENDENCIES sensor_msgs
)
ament_export_dependencies(rosidl_default_runtime)

ament_package()
