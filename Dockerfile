FROM python:3.12-slim AS base

# Non root by default. The agent reads customer data and should never run as root.
RUN useradd --create-home --shell /bin/bash cxagent
WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[api]"

COPY config ./config
COPY knowledge ./knowledge
COPY playbooks ./playbooks
COPY agents ./agents
COPY skills ./skills
COPY adapters ./adapters
COPY db ./db
COPY web ./web
COPY data ./data
COPY CLAUDE.md AGENTS.md ./

RUN mkdir -p /app/data && chown -R cxagent:cxagent /app
USER cxagent

ENV PYTHONUNBUFFERED=1 CXAGENT_LOG_LEVEL=INFO
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["python", "-m", "cxagent", "serve", "--port", "8000"]
