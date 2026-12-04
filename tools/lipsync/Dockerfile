# Lip-sync from speech (ADR 0002, ADR 0005): Rhubarb Lip Sync (MIT) finds mouth shapes in a WAV file,
# lipsync.py turns them into an ARKit face clip. espeak-ng speaks test lines when there is no recording.
FROM python:3.12-slim
ARG RHUBARB=1.14.0
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng unzip curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL -o /tmp/rhubarb.zip \
      https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v${RHUBARB}/Rhubarb-Lip-Sync-${RHUBARB}-Linux.zip \
    && unzip -q /tmp/rhubarb.zip -d /opt && mv /opt/Rhubarb-Lip-Sync-${RHUBARB}-Linux /opt/rhubarb && rm /tmp/rhubarb.zip \
    && chmod -R a+rX /opt/rhubarb
RUN pip install --no-cache-dir numpy==2.1.3
ENV PYTHONDONTWRITEBYTECODE=1 REPO=/repo PATH=/opt/rhubarb:$PATH
WORKDIR /repo
