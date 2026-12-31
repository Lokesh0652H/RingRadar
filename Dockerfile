FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml ./
COPY ml ./ml
COPY services ./services
COPY scripts ./scripts
COPY config ./config

RUN pip install --no-cache-dir -e .

EXPOSE 8000 8001 8101
