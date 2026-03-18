#!/bin/bash
# Script to generate Python code from protobuf definitions

set -e

echo "Generating Python code from proto files..."

# Generate Python protobuf and gRPC code
python -m grpc_tools.protoc \
    -I./proto \
    --python_out=. \
    --grpc_python_out=. \
    --pyi_out=. \
    ./proto/flight_service.proto

echo "Proto code generation complete!"
echo "Generated files:"
echo "  - proto/flight_service_pb2.py"
echo "  - proto/flight_service_pb2.pyi"
echo "  - proto/flight_service_pb2_grpc.py"
