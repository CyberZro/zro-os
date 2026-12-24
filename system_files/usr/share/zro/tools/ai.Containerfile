# AI and LLM security testing
FROM docker.io/library/node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git jq \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_TOOL_DIR=/opt/uv UV_TOOL_BIN_DIR=/usr/local/bin UV_PYTHON_INSTALL_DIR=/opt/python
RUN uv tool install --python 3.13 garak==0.18.0 \
 && uv tool install --python 3.13 pyrit==1.2.1 \
 && uv tool install --python 3.12 modelscan==0.8.8 \
 && uv tool install --python 3.13 snyk-agent-scan==0.7.5 \
 && uv tool install --python 3.13 semgrep==1.190.0 \
 && npm install -g --no-fund promptfoo@0.128.0
CMD ["bash"]
