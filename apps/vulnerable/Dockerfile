# Container image for the VULNERABLE Expense Claims API.
# Build from this folder:  docker build -t claims-api:vulnerable .

# Start from an official image that already has Python 3.12 on a small Debian.
# Pinned by digest (Chapter 4): a tag like 3.12-slim can point at different contents
# over time; a digest cannot. Pulled from mirror.gcr.io, Google's Docker Hub mirror,
# because Docker Hub refused anonymous pulls from GitHub's runners on 2026-12-16.
# Same official image: python:3.12-slim as of 2026-12-16.
FROM mirror.gcr.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# Every later path is relative to /app inside the image.
WORKDIR /app

# Copy the dependency list first and install it, before the code. Docker caches
# each step, so a code-only change reuses this slow layer instead of reinstalling.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Now the application code. Tests and the virtual environment stay out
# (see .dockerignore): they are not needed to run the app.
COPY app ./app

# Documents the port the app listens on. It opens nothing by itself.
EXPOSE 8000

# The command the container runs. 0.0.0.0 means "accept connections from outside
# this container"; 127.0.0.1 would only accept connections from inside it.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
