FROM python:3.12.16-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS build
WORKDIR /app
COPY requirements.lock pyproject.toml ./
RUN python -m pip install --no-cache-dir setuptools==84.2.1 \
    && python -m pip install --no-cache-dir --prefix=/install -r requirements.lock
COPY src ./src
RUN python -m pip install --no-cache-dir --prefix=/install --no-deps --no-build-isolation .

FROM python:3.12.16-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
COPY --from=build /install /usr/local
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "-m", "metronome"]
