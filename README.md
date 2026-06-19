# pratice-elastic-search

A minimal **FastAPI** app for practicing end-to-end integration with the **Elastic stack** — Elasticsearch, Elastic APM, Kibana — running locally via Docker Compose.

The interesting part is the **APM pipeline**: because the stack runs with security disabled (so Fleet is unavailable), APM data is routed through [**Vector**](https://vector.dev) into Elasticsearch instead of using the standard Fleet-managed APM integration.

## Architecture

```
FastAPI (elastic-apm agent)
  └─▶ apm-server  :8200   (Logstash / lumberjack output)
        └─▶ Vector :5044  (logstash source → reconstruct processor.event → route)
              └─▶ Elasticsearch  (apm-* indices)
                    └─▶ Kibana APM UI  (reads apm-*)
```

| Service        | Image                       | Port  | Role                                              |
| -------------- | --------------------------- | ----- | ------------------------------------------------- |
| `web`          | local build (`Dockerfile`)  | 8000  | FastAPI app, instrumented with the Elastic APM agent |
| `elasticsearch`| `elasticsearch:8.12.0`      | 9200  | Data store                                        |
| `apm-server`   | `apm-server:8.12.0`         | 8200  | Receives traces from the agent, outputs to Vector |
| `vector`       | `timberio/vector`           | 5044¹ | Transforms APM events and writes to Elasticsearch |
| `kibana`       | `kibana:8.12.0`             | 5601  | Observability / APM UI                            |

¹ internal only. A one-shot `apm-template-init` service installs the `apm-*` index template before any data is written.

## Prerequisites

- Docker + Docker Compose
- ~2 GB free RAM for the Elastic containers

## Running

```bash
docker compose up --build
```

Wait for Elasticsearch to become healthy (the other services wait for it automatically). Then:

| URL                              | What                       |
| -------------------------------- | -------------------------- |
| http://localhost:8000            | FastAPI app                |
| http://localhost:8000/es-status  | Elasticsearch connectivity |
| http://localhost:5601            | Kibana                     |
| http://localhost:9200            | Elasticsearch              |

The project directory is bind-mounted into the `web` container, so edits to `main.py` take effect on the next request (no rebuild needed). Rebuild only for dependency/`Dockerfile` changes:

```bash
docker compose up -d --build
```

## Endpoints

| Method | Path          | Response                                                      |
| ------ | ------------- | ------------------------------------------------------------ |
| GET    | `/`           | `{"message": "Hello World"}`                                 |
| GET    | `/es-status`  | `{"status": "connected", "details": {...}}` or an error body |

## Configuration

All configuration is environment-variable driven (with localhost fallbacks for running outside Docker):

| Variable                      | Default                   | Purpose                  |
| ----------------------------- | ------------------------- | ------------------------ |
| `ELASTICSEARCH_URL`           | `http://localhost:9200`   | Elasticsearch endpoint   |
| `ELASTIC_APM_SERVER_URL`      | `http://localhost:8200`   | APM server endpoint      |
| `ELASTIC_APM_SERVICE_NAME`    | `fastapi-app`             | Service name shown in APM |
| `ELASTIC_APM_ENVIRONMENT`     | `development`             | APM environment          |

`docker-compose.yml` overrides these to use the in-network service names.

## Viewing APM data in Kibana

1. Generate some traffic:
   ```bash
   curl http://localhost:8000/
   curl http://localhost:8000/es-status
   ```
2. Open the APM UI: **http://localhost:5601/app/apm/services**
3. Set the time range (top-right) to **Last 15 minutes** and refresh.
4. `fastapi-service` appears in the Services list, with transaction groups `GET /` and `GET /es-status`.

Quick health check that data reached Kibana:

```bash
curl -s "http://localhost:5601/internal/apm/has_data" -H "kbn-xsrf: true" -H "elastic-api-version: 2023-10-31"
# {"hasData":true}
```

### Known limitation

This pipeline gets APM data into Kibana **without Fleet or stack security**: the Services list, transaction groups, and raw trace/span data all work. However, the APM UI's **latency / throughput charts may render empty** — in 8.x those are computed from Fleet-integration-specific metric data streams (`metricset.name` / `metricset.interval` rollups) that this hand-rolled Vector pipeline does not reproduce. Full chart fidelity would require enabling stack security + Fleet + the official APM integration.

## Running locally without Docker

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

This expects Elasticsearch and APM server reachable at the localhost defaults (or set the env vars above).

## Tests

Uses FastAPI's `TestClient`; no running services required.

```bash
python -m unittest test_main.py                         # all tests
python -m unittest test_main.TestMain.test_read_main    # a single test
```

## Project layout

```
main.py                         FastAPI app + Elasticsearch/APM setup
test_main.py                    Tests
requirements.txt                Python dependencies
Dockerfile                      Image for the web service
docker-compose.yml              Full stack definition
apm-server.yml                  apm-server config (Logstash output → Vector)
vector/vector.yaml              Vector pipeline (APM events → Elasticsearch)
vector/apm-index-template.json  apm-* index template (mappings for the APM UI)
```
