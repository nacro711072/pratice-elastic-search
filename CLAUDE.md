# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A minimal FastAPI app used to practice integrating with the Elastic stack. It exposes a couple of endpoints and is instrumented end-to-end with Elasticsearch (data store / status check), Elastic APM (tracing), and Kibana (observability UI), all wired together via `docker-compose.yml`.

## APM data pipeline (important — non-standard)

The stack runs with **`xpack.security.enabled=false`**, which means **Fleet cannot be used** (Fleet requires Kibana security). Because the standard Elastic APM integration is installed via Fleet, APM data is instead routed through **Vector**:

```
FastAPI (elastic-apm agent) → apm-server (:8200, output = Logstash/lumberjack)
  → vector (:5044 logstash source) → Elasticsearch (apm-* indices) → Kibana APM UI
```

Key consequences future sessions must know:
- **apm-server uses a mounted minimal config** (`apm-server.yml`, single `output.logstash` namespace, `data_streams.wait_for_integration: false`). It does **not** write to Elasticsearch directly. Adding a second output namespace (e.g. ES) breaks startup with "more than one namespace configured accessing 'output'".
- **apm-server 8.x does NOT emit `processor.event`** (normally added by the Fleet ingest pipeline) and routes via a `data_stream` object. Vector reconstructs `processor.{event,name}` in `vector/vector.yaml` by inspecting which sub-object is present. Classification gotcha: a **raw transaction event carries both a `transaction` object and a `span` object holding only an id** (`span.id == transaction.id`), so classification keys on `transaction.name` vs `span.name`, not mere presence.
- Vector's `logstash` source injects a scalar `host` (peer IP) that collides with APM's `host` object — `vector.yaml` deletes `host`/`source_type`/`@metadata`.
- The **`apm-*` index template** (`vector/apm-index-template.json`) is required *before* data arrives (maps strings→`keyword`, plus `histogram`/`aggregate_metric_double` fields). It's applied by the one-shot `apm-template-init` compose service; persists in the `esdata` volume.
- Kibana's APM UI reads `apm-*` (it's in the default `xpack.apm.indices` patterns), so no Fleet/security needed. `GET http://localhost:5601/internal/apm/has_data` (header `kbn-xsrf: true`) returns `{"hasData":true}` once traffic flows; `fastapi-service` appears on the Services page with transaction groups `GET /` and `GET /es-status`.
- **Known limitation:** latency/throughput **charts** may be empty. The 8.x APM UI computes those from Fleet-integration-tagged metric data streams (`metricset.name`/`metricset.interval` rollups) that this hand-rolled pipeline does not reproduce. Full UI fidelity would require enabling stack security + Fleet + the APM integration.

## Commands

Run the full stack (app + Elasticsearch + APM server + Kibana):

```bash
docker compose up --build
```

- App: http://localhost:8000  ·  Elasticsearch: http://localhost:9200  ·  APM: http://localhost:8200  ·  Kibana: http://localhost:5601
- The project dir is bind-mounted into the `web` container (`.:/app`), so code edits are reflected without rebuilding the image.

Run the app standalone (expects Elasticsearch/APM reachable at the localhost defaults, or override via env vars):

```bash
uvicorn main:app --reload
```

Tests (uses FastAPI's `TestClient`, no running services required):

```bash
python -m unittest test_main.py          # all tests
python -m unittest test_main.TestMain.test_read_main   # single test
```

## Architecture notes

- **`main.py` is the entire application.** APM middleware and the Elasticsearch client are constructed at import time, before any request — so importing `main` (as the tests do) instantiates `make_apm_client` and `Elasticsearch(...)`. These constructors don't fail when the services are unreachable; connection errors surface only when a request actually calls them (e.g. `es.info()` in `/es-status`).
- **Configuration is entirely env-var driven** with localhost fallbacks: `ELASTICSEARCH_URL`, `ELASTIC_APM_SERVER_URL`, `ELASTIC_APM_SERVICE_NAME`, `ELASTIC_APM_ENVIRONMENT`. `docker-compose.yml` overrides these to point at the in-network service names (`elasticsearch:9200`, `apm-server:8200`). When adding config, follow the same `os.getenv(name, default)` pattern.
- The Elastic services are pinned to **8.12.0** with `xpack.security.enabled=false` — the app connects without auth. Keep the image versions in sync if you upgrade one.
