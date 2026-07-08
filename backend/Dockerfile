# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

# build-essential: necesario para compilar zxing-cpp (lectura de codigos de
# barras, usado por el modulo agente_cierre).
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

RUN DEBIAN_FRONTEND=noninteractive playwright install-deps chromium && playwright install chromium

COPY . .

RUN mkdir -p uploads outputs

EXPOSE 8010

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
