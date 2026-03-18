.PHONY: help proto install run docker-build docker-up docker-down clean test

help:
	@echo "Flight Service - Available Commands"
	@echo "===================================="
	@echo "make proto        - Generate Python code from proto files"
	@echo "make install      - Install Python dependencies"
	@echo "make run          - Run the service locally"
	@echo "make docker-build - Build Docker image"
	@echo "make docker-up    - Start all services with Docker Compose"
	@echo "make docker-down  - Stop all services"
	@echo "make clean        - Clean generated files"
	@echo "make test         - Run tests (to be implemented)"

proto:
	@echo "Generating Python code from proto files..."
	python -m grpc_tools.protoc \
		-I./proto \
		--python_out=. \
		--grpc_python_out=. \
		--pyi_out=. \
		./proto/flight_service.proto
	@echo "Proto generation complete!"

install:
	@echo "Installing dependencies..."
	pip install -r requirements.txt
	@echo "Dependencies installed!"

run: proto
	@echo "Starting Flight Service..."
	python -m app.main

docker-build:
	@echo "Building Docker image..."
	docker build -t flight-service:latest .
	@echo "Docker image built!"

docker-up:
	@echo "Starting services with Docker Compose..."
	docker-compose up -d
	@echo "Services started!"
	@echo "Flight Service: localhost:50051"
	@echo "PostgreSQL: localhost:5432"
	@echo "Redis: localhost:6379"

docker-up-debug:
	@echo "Starting services with debug tools..."
	docker-compose --profile debug up -d
	@echo "Services started!"
	@echo "Flight Service: localhost:50051"
	@echo "PostgreSQL: localhost:5432"
	@echo "Redis: localhost:6379"
	@echo "pgAdmin: http://localhost:5050"
	@echo "Redis Commander: http://localhost:8081"

docker-down:
	@echo "Stopping services..."
	docker-compose down
	@echo "Services stopped!"

docker-logs:
	docker-compose logs -f flight-service

clean:
	@echo "Cleaning generated files..."
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	rm -f proto/*_pb2.py proto/*_pb2.pyi proto/*_pb2_grpc.py
	@echo "Clean complete!"

test:
	@echo "Running tests..."
	@echo "Tests not yet implemented"
