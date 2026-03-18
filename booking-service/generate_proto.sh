#!/bin/bash
# Script to generate Python code from protobuf files

set -e

echo "Generating Python code from protobuf files..."

# Create proto directory if it doesn't exist
mkdir -p proto

# Generate Python code
python -m grpc_tools.protoc \
    -I. \
    --python_out=. \
    --grpc_python_out=. \
    proto/flight_service.proto

echo "Proto files generated successfully!"
echo "Generated files:"
echo "  - proto/flight_service_pb2.py"
echo "  - proto/flight_service_pb2_grpc.py"
