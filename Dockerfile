# The hosted server. Local use needs no container: pipx install the package.
FROM python:3.14-slim@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install . && apt-get purge -y git && apt-get autoremove -y && rm -rf /src
USER 10001:10001
WORKDIR /
EXPOSE 8080
ENTRYPOINT ["ezytech-mcp", "http", "--host", "0.0.0.0", "--port", "8080"]
