# Use an NVIDIA CUDA base image compatible with your Torch cu116 build
FROM nvidia/cuda:11.6.2-cudnn8-runtime-ubuntu20.04

# Prevent interactive prompts during package installation
ENV DEBIAN_FRONTEND=noninteractive

# Expose port 5003 for Flask
EXPOSE 5003


# Minimal set of system dependencies
RUN apt-get update && apt-get install -y \
    python3.9 \
    python3-pip \
    python3.9-dev \
    build-essential \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN ln -s /usr/bin/python3.9 /usr/bin/python

RUN python -m pip install --upgrade pip setuptools wheel

# Create work directory
WORKDIR /app

# Copy requirements
COPY requirements.txt .

# Install dependencies
# Note: --find-links is often needed for specific torch+cu versions
RUN pip install --no-cache-dir -r requirements.txt \
    --find-links https://download.pytorch.org/whl/cu116/torch_stable.html


# Clone DeOldify repo
RUN git clone https://github.com/jantic/DeOldify.git /app/DeOldify


# Copy the models in
COPY models /app/models


# Copy controller
COPY code/controller.py /app/controller.py


# Set working directory
#WORKDIR /app/DeOldify


# Add the directory PYTHONPATH code can be imported
ENV PYTHONPATH="/app/DeOldify"


# Run controller on startup
CMD ["python", "/app/controller.py"]

