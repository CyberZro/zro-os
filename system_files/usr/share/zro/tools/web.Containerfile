# Web, API and MCP testing
FROM docker.io/kalilinux/kali-rolling
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq python3 pipx npm \
      ffuf feroxbuster gobuster httpx-toolkit subfinder nuclei katana sqlmap nikto wafw00f whatweb \
      dalfox arjun mitmproxy testssl.sh wordlists seclists \
 && rm -rf /var/lib/apt/lists/*
ENV PIPX_HOME=/opt/pipx PIPX_BIN_DIR=/usr/local/bin
RUN pipx install snyk-agent-scan==0.7.5 && npm install -g --no-fund @modelcontextprotocol/inspector
CMD ["bash"]
