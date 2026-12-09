FROM node:24-slim AS settings
WORKDIR /build
COPY frontend/ ./
RUN npm install -g pnpm@11.25.0 && pnpm install --frozen-lockfile && pnpm run build

FROM python:3.12-slim
WORKDIR /srv/sidera
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home sidera
COPY --from=settings /build/dist frontend/dist
COPY app app
COPY config config
COPY alembic.ini .
COPY migrations migrations
RUN mkdir data && chown sidera data
USER sidera
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
