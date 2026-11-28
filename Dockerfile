FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MLFLOW_DISABLE_AGENT_HINT=1
WORKDIR /app
COPY requirements-dev.txt requirements.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
RUN useradd --uid 1000 --create-home app && mkdir -p /mlflow && chown app:app /mlflow /app
# Solo código: datos y credenciales nunca entran en la imagen.
COPY --chown=app:app pytest.ini ./
COPY --chown=app:app app ./app
COPY --chown=app:app evaluacion ./evaluacion
COPY --chown=app:app tests ./tests
COPY --chown=app:app scripts ./scripts
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
