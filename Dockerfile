FROM python:3.11-slim

# Install system dependencies required for Python packages
RUN apt-get update && apt-get install -y \
    gcc \
    libcairo2-dev \
    libpango1.0-dev \
    libgdk-pixbuf2.0-dev \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p cache config

# Expose port
EXPOSE 5110

# Set environment variables
ENV FLASK_APP=src/app.py
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src:$PYTHONPATH

# Development: Run with Flask's built-in server for hot reload
# Production: Use the commented gunicorn command below
CMD ["python", "src/app.py"]
# CMD ["gunicorn", "--bind", "0.0.0.0:5110", "--workers", "1", "--timeout", "120", "--chdir", "/app/src", "app:app"]