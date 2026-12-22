FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Tesseract OCR engine (English) for reading scanned papers; libgomp1 is needed by LightGBM.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# CPU-only PyTorch (~200 MB instead of ~2 GB with CUDA) for sentence-transformers.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch

# Dependencies first, from pyproject.toml alone (with an empty placeholder package), so this
# slow layer is cached and only rebuilt when the dependency list changes, not on code edits.
COPY pyproject.toml ./
RUN mkdir app && touch app/__init__.py \
    && pip install --no-cache-dir ".[dev]" \
    && rm -rf app build *.egg-info

# Bake the embedding model into the image so workers never download it at runtime.
ENV HF_HOME=/opt/hf
RUN python -c "from sentence_transformers import SentenceTransformer as S; \
S('sentence-transformers/all-MiniLM-L6-v2')"

# Now the code (cheap layers) and the package itself without re-resolving dependencies.
COPY app ./app
RUN pip install --no-cache-dir --no-deps . && rm -rf build *.egg-info

COPY alembic.ini ./
COPY migrations ./migrations
COPY tests ./tests

EXPOSE 8000
# Apply database migrations, then start the API.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
