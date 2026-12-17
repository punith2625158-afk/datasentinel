FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt requirements-api.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt && useradd -m -u 10001 audit && mkdir /data && chown audit:audit /data
COPY experiment.py audit_service.py product_service.py ./
COPY web/ ./web/
USER audit
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 REPAIRLENS_DB=/data/repairlens.sqlite3
EXPOSE 8000
CMD ["uvicorn", "product_service:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
