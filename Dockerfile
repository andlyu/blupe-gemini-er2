FROM python:3.14-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MUJOCO_GL=disable
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git libgl1 libegl1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN python -m venv /opt/er2 && /opt/er2/bin/pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt
COPY . .
RUN python tools/prepare.py && ER2_PYTHON=/opt/er2/bin/python ./preflight.sh
RUN useradd --system --uid 10001 --create-home er2 && mkdir -m 700 /app/run-data && chown -R er2:er2 /app/run-data /app/.blupe-cache
ENV YAM_RUN_NAMES_DATABASE=/app/run-data/run-names.sqlite3 \
    YAM_SUBMISSION_DATABASE=/app/run-data/queue-submissions.sqlite3 \
    YAM_SOCIAL_DATABASE=/app/run-data/run-socials.sqlite3 \
    YAM_ASSESSMENT_DATABASE=/app/run-data/run-assessments.sqlite3 \
    YAM_TASK_CLOUD_DATABASE=/app/run-data/task-cloud.sqlite3
USER er2
EXPOSE 8796
ENTRYPOINT ["/opt/er2/bin/python", "serve.py"]
CMD ["--bind", "0.0.0.0"]
