# Module M6 – Docker Sandbox Runtime – owner: Muhammad Azeen Waqas – implements FR-SB-01..03
# Sandbox image for running generated code and its tests (M6, FR-SB-01/02).
# Packages are installed at build time, so tests run with the network disabled.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_INDEX=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY requirements.txt /tmp/requirements.txt
RUN PIP_NO_INDEX=0 pip install --no-cache-dir -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt \
    && groupadd --gid 1000 sandbox \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin sandbox \
    && mkdir /workspace && chown 1000:1000 /workspace

# Non-root user (FR-SB-02)
USER 1000:1000
WORKDIR /workspace
CMD ["python", "-c", "print('sandbox ready')"]
