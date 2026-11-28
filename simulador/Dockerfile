FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN pip install --no-cache-dir psycopg2-binary==2.9.10 redis==5.2.1

COPY simulador.py .
RUN useradd --system --uid 10002 simulador
USER simulador

CMD ["python", "simulador.py"]
