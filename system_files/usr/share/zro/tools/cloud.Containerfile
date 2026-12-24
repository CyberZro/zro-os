# Cloud accounts, Kubernetes and infrastructure code
FROM docker.io/kalilinux/kali-rolling
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq awscli azure-cli trivy kubernetes-client gitleaks trufflehog \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_TOOL_DIR=/opt/uv UV_TOOL_BIN_DIR=/usr/local/bin UV_PYTHON_INSTALL_DIR=/opt/python
RUN uv tool install --python 3.13 prowler==5.55.0 \
 && uv tool install --python 3.13 scoutsuite==5.14.0 \
 && uv tool install --python 3.13 pacu==1.7.0 \
 && uv tool install --python 3.13 cloudsplaining==0.9.1 \
 && uv tool install --python 3.13 checkov
CMD ["bash"]
