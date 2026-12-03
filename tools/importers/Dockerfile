# Asset importers (ADR 0002, ADR 0004): Sketchfab, UV re-bake, eye remap. Run through ./run.
FROM python:3.12-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 REPO=/repo
WORKDIR /repo
