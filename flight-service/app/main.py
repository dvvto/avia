"""Main entry point for Flight Service gRPC server."""

import logging
import signal
import sys
from concurrent import futures

import grpc
from grpc_reflection.v1alpha import reflection

from app.config import config
from app.database import init_db, close_db
from app.auth import create_auth_interceptor
from app.service import FlightServiceServicer

# Import generated protobuf code
try:
    import flight_service_pb2
    import flight_service_pb2_grpc
except ImportError:
    print("ERROR: Protobuf code not generated. Run: python -m grpc_tools.protoc ...")
    sys.exit(1)

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


class GracefulShutdown:
    """Handle graceful shutdown of the gRPC server."""
    
    def __init__(self, server: grpc.Server):
        self.server = server
        self.is_shutting_down = False
        
        # Register signal handlers
        signal.signal(signal.SIGTERM, self._shutdown_handler)
        signal.signal(signal.SIGINT, self._shutdown_handler)
    
    def _shutdown_handler(self, signum, frame):
        """Handle shutdown signals."""
        if self.is_shutting_down:
            return
        
        self.is_shutting_down = True
        logger.info(f"Received signal {signum}, initiating graceful shutdown...")
        
        # Stop accepting new requests
        self.server.stop(grace=10)  # 10 second grace period
        
        # Close database connections
        close_db()
        
        logger.info("Graceful shutdown complete")
        sys.exit(0)


def serve():
    """Start the gRPC server."""
    logger.info("Starting Flight Service...")
    
    # Validate configuration
    try:
        config.validate()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    # Initialize database connection
    try:
        init_db()
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        sys.exit(1)
    
    # Create gRPC server with thread pool
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=config.GRPC_MAX_WORKERS),
        interceptors=[create_auth_interceptor()],
        options=[
            ('grpc.max_send_message_length', 50 * 1024 * 1024),  # 50MB
            ('grpc.max_receive_message_length', 50 * 1024 * 1024),  # 50MB
            ('grpc.keepalive_time_ms', 30000),  # 30 seconds
            ('grpc.keepalive_timeout_ms', 10000),  # 10 seconds
            ('grpc.keepalive_permit_without_calls', True),
            ('grpc.http2.max_pings_without_data', 0),
        ]
    )
    
    # Register service
    flight_service_pb2_grpc.add_FlightServiceServicer_to_server(
        FlightServiceServicer(),
        server
    )
    
    # Enable reflection for debugging (optional, can be disabled in production)
    SERVICE_NAMES = (
        flight_service_pb2.DESCRIPTOR.services_by_name['FlightService'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)
    
    # Bind to port
    server_address = f'[::]:{config.GRPC_PORT}'
    server.add_insecure_port(server_address)
    
    # Start server
    server.start()
    logger.info(f"Flight Service listening on {server_address}")
    logger.info(f"gRPC server started with {config.GRPC_MAX_WORKERS} workers")
    
    # Setup graceful shutdown
    shutdown_handler = GracefulShutdown(server)
    
    # Wait for termination
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
        shutdown_handler._shutdown_handler(signal.SIGINT, None)


if __name__ == '__main__':
    serve()
