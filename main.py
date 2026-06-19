import os
from fastapi import FastAPI
from elasticsearch import Elasticsearch
from elasticapm.contrib.starlette import ElasticAPM, make_apm_client

app = FastAPI()

# --- Elastic APM Setup ---
apm_client = make_apm_client({
    'SERVICE_NAME': os.getenv("ELASTIC_APM_SERVICE_NAME", "fastapi-app"),
    'SERVER_URL': os.getenv("ELASTIC_APM_SERVER_URL", "http://localhost:8200"),
    'ENVIRONMENT': os.getenv("ELASTIC_APM_ENVIRONMENT", "development"),
})
app.add_middleware(ElasticAPM, client=apm_client)

# --- Elasticsearch Setup ---
ES_URL = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
es = Elasticsearch(ES_URL)

@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.get("/es-status")
async def es_status():
    try:
        info = es.info()
        return {"status": "connected", "details": info.body}
    except Exception as e:
        return {"status": "error", "message": str(e)}
