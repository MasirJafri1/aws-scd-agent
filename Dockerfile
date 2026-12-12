FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

COPY requirements.lock.txt /app/requirements.lock.txt
RUN pip install --upgrade pip \
    && grep -vi '^pywin32==' /app/requirements.lock.txt > /tmp/requirements-linux.txt \
    && pip install -r /tmp/requirements-linux.txt \
    && rm -f /tmp/requirements-linux.txt

COPY --chown=appuser:appuser app.py /app/app.py
COPY --chown=appuser:appuser pyproject.toml /app/pyproject.toml
COPY --chown=appuser:appuser .streamlit /app/.streamlit
COPY --chown=appuser:appuser starterkit /app/starterkit
COPY --chown=appuser:appuser sample_data /app/sample_data

USER appuser

EXPOSE 8501
VOLUME ["/app/data"]

CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
