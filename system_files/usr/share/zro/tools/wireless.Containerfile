# Wi-Fi, Bluetooth and software radio. Runs as root so it can reach the USB adapters.
FROM docker.io/kalilinux/kali-rolling
RUN apt-get update && apt-get install -y --no-install-recommends \
      iproute2 iw usbutils aircrack-ng hcxdumptool hcxtools bettercap kismet wireshark-common tshark \
      rtl-sdr hackrf rtl-433 bluez multimon-ng gnuradio \
 && rm -rf /var/lib/apt/lists/*
CMD ["bash"]
