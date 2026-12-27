# La API en una caja, sin el modelo: lee con las lecturas grabadas o con las reglas a mano.
# La arma y la prende `docker compose up` (ver compose.yaml).

# La página se arma en otra caja, que después se tira: Node no hace falta para atender.
FROM node:26.13-slim AS page
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app
COPY requirements-docker.txt .
RUN pip install -r requirements-docker.txt
RUN useradd --no-create-home --uid 1000 inbox

COPY invoices invoices
COPY samples samples
COPY serve.py ./
COPY --from=page /web/dist web/dist

USER inbox
EXPOSE 8070
HEALTHCHECK --interval=3s --retries=20 CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8070/healthz')"]

# Adentro de la caja hay que escuchar en 0.0.0.0. Quién la ve desde afuera lo decide compose.yaml.
CMD ["python", "serve.py", "--host", "0.0.0.0"]
