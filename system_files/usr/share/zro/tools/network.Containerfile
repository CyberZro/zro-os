# Network discovery and Windows domain testing
FROM docker.io/kalilinux/kali-rolling
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq iproute2 dnsutils \
      nmap masscan naabu netexec responder impacket-scripts bloodhound.py certipy-ad enum4linux-ng \
      smbclient ldap-utils snmp hydra hashcat john chisel ligolo-ng tcpdump tshark metasploit-framework \
 && rm -rf /var/lib/apt/lists/*
CMD ["bash"]
