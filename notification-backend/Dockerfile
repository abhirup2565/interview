# Recipe for the notification service image (same layout as the recruitment backend). Each instruction adds a layer; Docker reuses
# unchanged layers from its cache, so the order goes from "rarely changes" to "often changes".

# 1. Base image: Debian with Python 3.13 (the same version as the local venv), "slim" = small.
FROM python:3.13.5-slim

# 2. Python settings for containers:
#    - no .pyc files (the image is rebuilt, never reused between versions)
#    - unbuffered output, so log lines reach `docker logs` immediately
#    - pip without its cache, to keep the image small
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# 3. Dependencies first, in their own layer: this slow step is only re-run when
#    requirements.txt changes, not on every code change.
COPY requirements.txt .
RUN pip install -r requirements.txt

# 4. A normal user to run the app. If someone breaks into the app, they aren't root.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/storage \
    && chown app:app /app/storage

# 5. The code (what changes most often comes last).
COPY --chown=app:app app ./app

USER app

# Documentation only: the port the app listens on inside the container.
EXPOSE 8000

# 6. Docker asks this every 30 s; `docker ps` then shows the container as healthy or unhealthy.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"

# 7. Start the API. 0.0.0.0 = accept connections from outside the container
#    (127.0.0.1 would only accept them from inside it).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
