FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RETRIEVAL_MODE=hybrid \
    EMBED_MODEL_NAME=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 \
    EMBED_MODEL_DIR=/opt/models \
    HF_HOME=/tmp/hf \
    HF_HUB_OFFLINE=1

WORKDIR /srv

COPY services/demo-assistant/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

# The embedding model is downloaded once, at build time, and read offline at run time.
RUN HF_HUB_OFFLINE=0 python -c "import os; from fastembed import TextEmbedding; \
TextEmbedding(model_name=os.environ['EMBED_MODEL_NAME'], cache_dir=os.environ['EMBED_MODEL_DIR'])" \
 && chmod -R a+rX /opt/models

COPY services/demo-assistant/app ./app

RUN groupadd --gid 10001 app && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin app

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
