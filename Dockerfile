FROM python:3.12-slim

# yoraito-core is installed from GitHub, so the image needs git.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY src ./src
RUN pip install --no-cache-dir .

# Add the packs this deployment serves, for example:
#   docker build --build-arg PACKS="yoraito-model-diff yoraito-sync" .
# They must be installed in the same environment as yoraito-mcp.
ARG PACKS=""
RUN if [ -n "$PACKS" ]; then pip install --no-cache-dir $PACKS; fi

ENV YORAITO_MCP_HOST=0.0.0.0 \
    PORT=8000
EXPOSE 8000
CMD ["yoraito-mcp", "serve", "--host", "0.0.0.0", "--port", "8000"]
