FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime

# Set the working directory in the container
WORKDIR /app

ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=Europe/Dublin

RUN ln -fs /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    git \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Upgrade pip to the latest version
RUN python -m pip install -U pip


# Install the application dependencies
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt


# Clone DDColor repo
RUN git clone https://github.com/piddnad/DDColor /app/DDColor


# Install DDColor
RUN pip install -e /app/DDColor --no-build-isolation


# Need to use opencv-python-headless instead of normal version
# Welcome to dependancy hell...
RUN pip uninstall opencv-python --yes
RUN pip install --force-reinstall --no-cache-dir opencv-python-headless==4.7.0.72
RUN pip uninstall numpy --yes
RUN pip install numpy==1.24.3


# Copy controller
COPY code/controller.py /app/controller.py

# Copy the models in
COPY models models

# Expose port 5001 for Flask
EXPOSE 5001

# Run controller on startup
CMD ["python", "/app/controller.py"]

