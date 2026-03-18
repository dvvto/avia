"""Redis client for caching operations."""

import json
import logging
from typing import Optional, Any

import redis
from redis.exceptions import RedisError

from app.config import config

logger = logging.getLogger(__name__)


class RedisClient:
    """Redis client wrapper with caching utilities."""
    
    def __init__(self):
        """Initialize Redis connection."""
        self.client: Optional[redis.Redis] = None
        self._connect()
    
    def _connect(self) -> None:
        """Establish connection to Redis."""
        try:
            self.client = redis.from_url(
                config.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30
            )
            # Test connection
            self.client.ping()
            logger.info("Redis connection established successfully")
        except RedisError as e:
            logger.error(f"Failed to connect to Redis: {e}")
            self.client = None
    
    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.
        
        Args:
            key: Cache key
            
        Returns:
            Cached value (deserialized from JSON) or None if not found
        """
        if not self.client:
            logger.warning("Redis client not available, cache miss")
            return None
        
        try:
            value = self.client.get(key)
            if value:
                logger.debug(f"Cache HIT: {key}")
                return json.loads(value)
            else:
                logger.debug(f"Cache MISS: {key}")
                return None
        except (RedisError, json.JSONDecodeError) as e:
            logger.error(f"Redis GET error for key '{key}': {e}")
            return None
    
    def set(self, key: str, value: Any, ttl: int) -> bool:
        """
        Set value in cache with TTL.
        
        Args:
            key: Cache key
            value: Value to cache (will be serialized to JSON)
            ttl: Time-to-live in seconds
            
        Returns:
            True if successful, False otherwise
        """
        if not self.client:
            logger.warning("Redis client not available, skipping cache set")
            return False
        
        try:
            serialized = json.dumps(value, default=str)
            self.client.setex(key, ttl, serialized)
            logger.debug(f"Cache SET: {key} (TTL: {ttl}s)")
            return True
        except (RedisError, TypeError, ValueError) as e:
            logger.error(f"Redis SET error for key '{key}': {e}")
            return False
    
    def delete(self, key: str) -> bool:
        """
        Delete key from cache.
        
        Args:
            key: Cache key to delete
            
        Returns:
            True if successful, False otherwise
        """
        if not self.client:
            logger.warning("Redis client not available, skipping cache delete")
            return False
        
        try:
            self.client.delete(key)
            logger.debug(f"Cache DELETE: {key}")
            return True
        except RedisError as e:
            logger.error(f"Redis DELETE error for key '{key}': {e}")
            return False
    
    def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching a pattern.
        
        Args:
            pattern: Pattern to match (e.g., "search:SVO:LED:*")
            
        Returns:
            Number of keys deleted
        """
        if not self.client:
            logger.warning("Redis client not available, skipping pattern delete")
            return 0
        
        try:
            deleted_count = 0
            for key in self.client.scan_iter(match=pattern):
                self.client.delete(key)
                deleted_count += 1
            
            if deleted_count > 0:
                logger.debug(f"Cache DELETE pattern '{pattern}': {deleted_count} keys")
            return deleted_count
        except RedisError as e:
            logger.error(f"Redis DELETE pattern error for '{pattern}': {e}")
            return 0
    
    def close(self) -> None:
        """Close Redis connection."""
        if self.client:
            self.client.close()
            logger.info("Redis connection closed")


# Global Redis client instance
redis_client = RedisClient()


def get_flight_cache_key(flight_id: int) -> str:
    """Generate cache key for flight data."""
    return f"flight:{flight_id}"


def get_search_cache_key(origin: str, destination: str, date: str) -> str:
    """Generate cache key for search results."""
    return f"search:{origin}:{destination}:{date}"


def invalidate_flight_cache(flight_id: int) -> None:
    """Invalidate cache for a specific flight."""
    key = get_flight_cache_key(flight_id)
    redis_client.delete(key)
    logger.info(f"Invalidated cache for flight {flight_id}")
