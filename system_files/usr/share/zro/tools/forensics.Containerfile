# Forensics and malware triage. This toolbox always runs without a network.
FROM docker.io/kalilinux/kali-rolling
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates jq file xxd sleuthkit bulk-extractor foremost binwalk yara libimage-exiftool-perl \
      radare2 tshark plaso hashdeep ewf-tools chainsaw pipx \
 && rm -rf /var/lib/apt/lists/*
ENV PIPX_HOME=/opt/pipx PIPX_BIN_DIR=/usr/local/bin
RUN pipx install "volatility3==2.28.2" && pipx install oletools
CMD ["bash"]
