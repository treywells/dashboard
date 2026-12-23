FROM node:22-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY --from=web /src/dist ./dist
RUN useradd --uid 1000 app && mkdir -m 700 /data && chown app /data
USER app
# HOST: reachable through Docker's port mapping. Publish the port on 127.0.0.1 only.
ENV DATA_DIR=/data HOST=0.0.0.0 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000
# Python ignores an unhandled SIGTERM as PID 1; it does handle SIGINT.
STOPSIGNAL SIGINT
CMD ["python", "manage.py", "serve"]
