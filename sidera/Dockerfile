FROM python:3.12-slim
WORKDIR /srv/sidera
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home sidera
COPY app app
COPY config config
COPY alembic.ini .
COPY migrations migrations
RUN mkdir data && chown sidera data
USER sidera
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
