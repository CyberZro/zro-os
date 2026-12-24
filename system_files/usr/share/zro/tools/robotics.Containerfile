# Robotics research without hardware: ROS 2, simulated CAN traffic and protocol work
FROM docker.io/library/ros:lyrical
RUN apt-get update && apt-get install -y --no-install-recommends \
      can-utils python3-can python3-scapy nmap tshark git curl \
 && rm -rf /var/lib/apt/lists/*
CMD ["bash"]
