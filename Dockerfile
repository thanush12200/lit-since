# The morning job: python -m pipeline.lastnight
#
#   docker build -t lit-since .
#   docker run --rm -v "$PWD/data:/data" lit-since
#
# The pictures appear in /data/site/wallpaper, and NASA's own ones stay in /data/work for three days.
# User 10001 must be allowed to write to the folder. On a Mac the job needed up to 1.4 GB of memory and
# less than a minute.
# Exit code 3 means that the pictures of the night are not complete yet: run it again later.

FROM python:3.13-slim

WORKDIR /src
COPY pyproject.toml LICENSE ./
COPY pipeline ./pipeline
COPY agent ./agent
RUN pip install --no-cache-dir . && rm -rf /src/*

RUN useradd --uid 10001 --no-create-home lit && install -d -o lit -g lit /data
USER lit
WORKDIR /data
ENV LIT_WORK=/data/work LIT_SITE=/data/site PYTHONUNBUFFERED=1

CMD ["python", "-m", "pipeline.lastnight"]
