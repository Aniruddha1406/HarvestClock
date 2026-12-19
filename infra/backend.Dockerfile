# Production API image. Local and CI builds use SQLite and do not call AWS.
FROM python:3.12-slim

WORKDIR /work

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HARVESTCLOCK_REPOSITORY=sqlite \
    HARVESTCLOCK_SQLITE_PATH=/work/data/harvestclock.sqlite \
    LOG_LEVEL=INFO

RUN useradd --create-home --uid 10001 harvest

COPY backend/requirements.txt backend/requirements.txt
COPY backend/app/optimizer/requirements.txt backend/app/optimizer/requirements.txt
RUN pip install --no-cache-dir \
    -r backend/requirements.txt \
    -r backend/app/optimizer/requirements.txt

COPY --chown=harvest:harvest backend backend
COPY --chown=harvest:harvest contracts/fixtures contracts/fixtures
RUN mkdir -p /work/data && chown harvest:harvest /work/data

USER harvest
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
