# Container image for the HARDENED Expense Claims API.
# Build from this folder:  docker build -t claims-api:hardened .

# Same base image as the vulnerable app, pinned by digest (Chapter 4).
FROM mirror.gcr.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The code is owned by root, readable by everyone and writable by no one: the app user
# can run it but never change it. The chmod is not optional: COPY keeps the files'
# permissions from the build machine, and on a laptop those can be owner-only
# (-rw-------). Owned by root, such files are unreadable to user 10001, and the app
# crashed with "Permission denied: /app/app/__init__.py" (Chapter 5, What broke).
COPY app ./app
RUN chmod -R a=rX /app

# Non-root (fixes Trivy DS-0002 and the uid=0(root) of Chapter 1, attack 9). A fixed
# numeric ID, so Kubernetes can check runAsNonRoot without reading /etc/passwd.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER 10001

EXPOSE 8000

# Docker-level health check (Trivy DS-0026). Kubernetes uses its own probes instead.
HEALTHCHECK --interval=30s --timeout=3s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
