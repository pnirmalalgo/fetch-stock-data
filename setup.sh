#!/bin/bash
# 
# setup.sh
# Script to build the Docker image and run the stock data fetch job.

IMAGE_NAME="stock-data-fetcher:latest"

echo "Building Docker image: $IMAGE_NAME"
# The '.' indicates the Dockerfile is in the current directory
docker build -t $IMAGE_NAME .

if [ $? -eq 0 ]; then
    echo "Docker image built successfully."
    echo " "
    echo "--- Simulating Cron Job Execution ---"
    
    # Run the container. The logs will be printed to your console.
    # The container will exit immediately after the script finishes.
    # We use --rm to clean up the container after it runs.
    docker run --rm $IMAGE_NAME

    echo " "
    echo "Execution finished."
    echo "To view the generated/updated DB file (market_data.db) inside a persistent directory,"
    echo "you would typically add a volume mount to the 'docker run' command."
else
    echo "Docker image build failed."
fi