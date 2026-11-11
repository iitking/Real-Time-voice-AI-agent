FROM python:3.12-slim

WORKDIR /app

# Install system dependencies (build-essential, curl, libsndfile)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir \
    fastapi \
    "uvicorn[standard]" \
    websockets \
    pydantic \
    pydantic-settings \
    httpx \
    numpy \
    scipy \
    pytest \
    pytest-asyncio \
    python-dotenv \
    edge-tts \
    tabulate

COPY . .

EXPOSE 8000

CMD ["uvicorn", "src.server.main:app", "--host", "0.0.0.0", "--port", "8000"]
