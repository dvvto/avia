"""gRPC authentication interceptor for JWT validation."""

import logging
from typing import Callable, Any

import grpc
import jwt
from jwt.exceptions import InvalidTokenError

from app.config import config

logger = logging.getLogger(__name__)


class AuthInterceptor(grpc.ServerInterceptor):
    """gRPC interceptor for JWT authentication."""
    
    def __init__(self):
        """Initialize the authentication interceptor."""
        self.jwt_secret = config.JWT_SECRET
        self.jwt_algorithm = config.JWT_ALGORITHM
    
    def intercept_service(
        self,
        continuation: Callable,
        handler_call_details: grpc.HandlerCallDetails
    ) -> grpc.RpcMethodHandler:
        """
        Intercept gRPC calls to validate JWT tokens.
        
        Args:
            continuation: Function to continue the call chain
            handler_call_details: Details about the RPC call
            
        Returns:
            RPC method handler or error
        """
        # Extract metadata from the call
        metadata = dict(handler_call_details.invocation_metadata)
        
        # Check for authorization header
        auth_header = metadata.get("authorization", "")
        
        if not auth_header:
            logger.warning(f"Missing authorization header for {handler_call_details.method}")
            return self._unauthenticated_handler()
        
        # Extract token from "Bearer <token>" format
        if not auth_header.startswith("Bearer "):
            logger.warning(f"Invalid authorization header format for {handler_call_details.method}")
            return self._unauthenticated_handler()
        
        token = auth_header[7:]  # Remove "Bearer " prefix
        
        # Validate JWT token
        try:
            payload = jwt.decode(
                token,
                self.jwt_secret,
                algorithms=[self.jwt_algorithm]
            )
            logger.debug(f"Authenticated request for {handler_call_details.method}: {payload.get('sub', 'unknown')}")
            
            # Token is valid, continue with the request
            return continuation(handler_call_details)
            
        except InvalidTokenError as e:
            logger.warning(f"Invalid JWT token for {handler_call_details.method}: {e}")
            return self._unauthenticated_handler()
    
    def _unauthenticated_handler(self) -> grpc.RpcMethodHandler:
        """Return an unauthenticated error handler."""
        def abort(ignored_request, context):
            context.abort(
                grpc.StatusCode.UNAUTHENTICATED,
                "Missing or invalid authentication token"
            )
        
        return grpc.unary_unary_rpc_method_handler(
            abort,
            request_deserializer=lambda x: x,
            response_serializer=lambda x: x
        )


def create_auth_interceptor() -> AuthInterceptor:
    """
    Create and return an authentication interceptor.
    
    Returns:
        AuthInterceptor instance
    """
    return AuthInterceptor()
