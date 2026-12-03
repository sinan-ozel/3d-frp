# NIF reader (Skyrim and other Gamebryo meshes and skeletons), ADR 0002. Run through ./run nif_info.
# PyFFI is the NifTools project's pure-Python NIF library; PyNifly needs a Windows DLL, so it is not used.
FROM python:3.11-slim
RUN pip install --no-cache-dir "PyFFI==2.2.4.dev3" numpy==2.1.3
ENV PYTHONDONTWRITEBYTECODE=1 REPO=/repo
WORKDIR /repo
