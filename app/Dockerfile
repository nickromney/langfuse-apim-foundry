FROM python:3.13.18-slim-bookworm@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock /app/
RUN pip install --no-cache-dir --require-hashes -r /app/requirements.lock
COPY demo.py probe.py /app/
USER 10001:10001
