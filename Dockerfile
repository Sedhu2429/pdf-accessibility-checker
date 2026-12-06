# Sandbox-friendly image: docker build -t pdf-a11y . && docker run --rm -v "$PWD:/work:ro" pdf-a11y file.pdf --format md
FROM python:3.12-slim
RUN useradd -m -u 10001 app
COPY pyproject.toml README.md /src/
COPY skills /src/skills
RUN pip install --no-cache-dir "/src[all]" && rm -rf /src
USER app
WORKDIR /work
ENTRYPOINT ["pdf-a11y"]
