FROM python:3.11-slim
LABEL description="ROS1→ROS2 Migration Analysis Agent — dronomy.io"
RUN apt-get update && apt-get install -y --no-install-recommends unzip && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY agent/ros1_analyzer.py    ./agent/ros1_analyzer.py
COPY agent/modern_evaluator.py ./agent/modern_evaluator.py
COPY agent/run_modern_eval.py  ./agent/run_modern_eval.py
VOLUME ["/app/reports", "/repos"]
