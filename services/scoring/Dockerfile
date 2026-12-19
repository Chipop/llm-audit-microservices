FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DL_MODEL_DIR=/opt/models \
    DL_MODEL_NAME=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 \
    HF_HOME=/tmp/hf \
    HF_HUB_OFFLINE=1 \
    FASTEMBED_CACHE_PATH=/tmp/fastembed \
    MPLCONFIGDIR=/tmp/mpl \
    JUDGE_PROVIDER=fake

WORKDIR /app

COPY services/scoring/requirements.txt .
RUN pip install -r requirements.txt

# Le modèle d'embedding est téléchargé UNE fois, à la construction de l'image.
# À l'exécution il est lu dans /opt/models, sans réseau (HF_HUB_OFFLINE=1 posé plus haut,
# donc on le désactive seulement pour cette étape).
RUN HF_HUB_OFFLINE=0 python -c "import os; from fastembed import TextEmbedding; \
TextEmbedding(model_name=os.environ['DL_MODEL_NAME'], cache_dir=os.environ['DL_MODEL_DIR'])" \
 && chmod -R a+rX /opt/models

COPY services/scoring/app ./app
COPY services/scoring/models ./models

USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
