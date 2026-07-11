FROM python:3.12.10-slim-bookworm@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

RUN useradd --create-home --uid 1000 --shell /bin/bash agent

WORKDIR /app

COPY asteria /app/asteria
COPY docs /app/docs
COPY evidence /app/evidence
COPY state /app/state

RUN mkdir -p /app/output /logs/agent /logs/verifier \
    && chown -R agent:agent /app/asteria /app/state /app/output /logs/agent \
    && chown -R root:root /app/docs /app/evidence \
    && chmod -R a-w /app/docs /app/evidence \
    && find /app/docs /app/evidence -type d -exec chmod 0555 {} + \
    && find /app/docs /app/evidence -type f -exec chmod 0444 {} +

USER agent

CMD ["sleep", "infinity"]
