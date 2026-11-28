# Jarvis voice gateway: upstream xiaozhi-server + extensions/jarvis, cloud ASR/TTS only.
# Build context is main/xiaozhi-server; Dockerfile.dockerignore keeps data/ (secrets),
# tmp/, local venvs and caches out of the image. Config is mounted at runtime.
FROM python:3.10-slim

# deb.debian.org is very slow from mainland China; use the Aliyun mirror.
RUN sed -i 's#deb.debian.org#mirrors.aliyun.com#g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends libopus0 ffmpeg \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/tmp

WORKDIR /app

COPY extensions/jarvis/requirements-cloud.lock.txt /tmp/requirements.txt
# Aliyun only: files.pythonhosted.org drops TLS connections from the home network.
RUN pip install --index-url https://mirrors.aliyun.com/pypi/simple/ \
        --default-timeout=120 --retries 5 -r /tmp/requirements.txt

# Upstream writes under the app tree at runtime (config/assets, data/bin, tmp);
# the container runs as UID 1000 (compose `user:`), so it owns /app.
COPY --chown=1000:1000 . .
RUN chown 1000:1000 /app

EXPOSE 18000 18003
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:18003/xiaozhi/ota/', timeout=3).read()"

CMD ["python", "run_jarvis.py"]
