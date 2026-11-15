# The comms_and_voice image (same layout as the other services). Unchanged layers come from
# Docker's cache, so the order goes from "rarely changes" to "often changes".
FROM python:3.13.5-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# Dependencies first: the slow layer, re-run only when requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

# A normal user to run the app.
RUN useradd --create-home --uid 1000 app

COPY --chown=app:app app ./app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"

# WebSockets: uvicorn[standard] brings the "websockets" library that serves them.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
