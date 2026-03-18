# Multi-stage Dockerfile for Booking Service

# Stage 1: Build stage for generating protobuf files
FROM python:3.11-slim AS builder

WORKDIR /app

# Install system dependencies for protobuf compilation
RUN apt-get update && apt-get install -y --no-install-recommends \
    protobuf-compiler \
    && rm -rf /var/lib/apt/lists/*

# Copy proto file
COPY proto/flight_service.proto proto/

# Install grpcio-tools for Python protobuf generation
RUN pip install --no-cache-dir grpcio-tools==1.60.0

# Generate Python code from proto file
RUN python -m grpc_tools.protoc \
    -I. \
    --python_out=. \
    --grpc_python_out=. \
    proto/flight_service.proto

# Stage 2: Runtime stage
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy generated protobuf files from builder stage
COPY --from=builder /app/proto /app/proto

# Copy application code
COPY app/ app/

# Create non-root user for security
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose API port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# Run the application
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
