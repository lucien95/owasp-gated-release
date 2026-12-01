# Container image for the VULNERABLE Expense Claims API.
# Build from this folder:  docker build -t claims-api:vulnerable .

# Start from an official image that already has Python 3.12 on a small Debian.
FROM python:3.12-slim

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
