# A face from a photo (docs/agents/face_from_photo.md): MediaPipe Face Landmarker (Apache 2.0) and the
# fitting to a group's head. Run through ./run face_landmarks and ./run face_fit.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
# the model: Google's face landmarker bundle (face detector, 478-point mesh, 52 blendshapes), Apache 2.0, kept in
# this folder so building needs no network. From https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
COPY face_landmarker.task /models/face_landmarker.task
RUN chmod 644 /models/face_landmarker.task
ENV PYTHONDONTWRITEBYTECODE=1 REPO=/repo MODEL=/models/face_landmarker.task
WORKDIR /repo
