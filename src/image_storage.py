import os
import requests
from datetime import datetime
from typing import Optional
import logging
from minio import Minio
from minio.error import S3Error
import io
import redis
import base64
import json

logger = logging.getLogger(__name__)

class ImageStorage:
    """Handle display image storage in MinIO organized by display ID"""
    
    def __init__(self):
        # MinIO configuration
        self.minio_endpoint = 'http://192.168.69.197:9000'  # Local MinIO
        self.minio_access_key = 'firelog'
        self.minio_secret_key = 'fire_p@ssword1'
        self.bucket_name = 'infohud-images'
        
        # Initialize MinIO client
        self.client = Minio(
            '192.168.69.197:9000',
            access_key=self.minio_access_key,
            secret_key=self.minio_secret_key,
            secure=False
        )
        
        # Ensure bucket exists
        try:
            if not self.client.bucket_exists(self.bucket_name):
                self.client.make_bucket(self.bucket_name)
                logger.info(f"Created bucket: {self.bucket_name}")
        except S3Error as e:
            logger.error(f"Error checking/creating bucket: {e}")
        
        # Initialize Redis connection for caching
        redis_host = os.getenv('REDIS_HOST', 'localhost')
        redis_port = int(os.getenv('REDIS_PORT', 6379))
        
        try:
            self.redis = redis.Redis(
                host=redis_host,
                port=redis_port,
                db=1,  # Use db=1 for image cache
                decode_responses=False  # We'll handle encoding/decoding
            )
            self.redis.ping()
            self.cache_enabled = True
            logger.info(f"Redis cache enabled for image storage")
        except Exception as e:
            logger.warning(f"Redis cache not available: {e}")
            self.redis = None
            self.cache_enabled = False
        
        # Cache TTL (1 hour)
        self.cache_ttl = 3600
        
    def upload_display_image(self, display_id: str, file_data: bytes, filename: str, content_type: str = 'image/jpeg') -> Optional[dict]:
        """
        Upload a display image to MinIO
        
        Args:
            display_id: Display identifier for organization
            file_data: Image file data
            filename: Original filename
            content_type: MIME type of the image
            
        Returns:
            Dict with image info or None on failure
        """
        try:
            # Create object name with display ID folder structure
            # Format: display_id/images/timestamp_filename
            now = datetime.now()
            timestamp = now.strftime('%Y%m%d_%H%M%S')
            # Sanitize filename
            safe_filename = "".join(c for c in filename if c.isalnum() or c in ".-_")
            object_name = f"{display_id}/images/{timestamp}_{safe_filename}"
            
            # Upload to MinIO
            file_stream = io.BytesIO(file_data)
            self.client.put_object(
                self.bucket_name,
                object_name,
                file_stream,
                length=len(file_data),
                content_type=content_type
            )
            
            # Return image info
            image_info = {
                'object_name': object_name,
                'url': f"{self.minio_endpoint}/{self.bucket_name}/{object_name}",
                'display_id': display_id,
                'filename': filename,
                'uploaded_at': now.isoformat(),
                'size': len(file_data)
            }
            
            logger.info(f"Uploaded display image for display {display_id}: {object_name}")
            
            # Clear list cache for this display and all displays
            if self.cache_enabled:
                try:
                    self.redis.delete(f"image_list:{display_id}")
                    self.redis.delete(f"image_list:all")
                    logger.debug(f"Cleared image list cache after upload")
                except Exception as e:
                    logger.warning(f"Redis cache delete error: {e}")
            
            return image_info
                
        except Exception as e:
            logger.error(f"Error uploading display image: {e}")
            return None
    
    def list_display_images(self, display_id: str = None) -> list:
        """
        List display images, optionally filtered by display ID with Redis caching
        
        Args:
            display_id: Optional display ID to filter by
            
        Returns:
            List of image info dicts
        """
        # Check Redis cache first
        cache_key = f"image_list:{display_id or 'all'}"
        if self.cache_enabled:
            try:
                cached_data = self.redis.get(cache_key)
                if cached_data:
                    logger.debug(f"Image list cache hit for {display_id or 'all'}")
                    return json.loads(cached_data)
            except Exception as e:
                logger.warning(f"Redis cache read error: {e}")
        
        try:
            images = []
            prefix = f"{display_id}/" if display_id else ""

            # List objects in bucket
            objects = self.client.list_objects(self.bucket_name, prefix=prefix, recursive=True)

            for obj in objects:
                # Skip .keep files
                if obj.object_name.endswith('.keep'):
                    continue

                # Parse object name to get info
                parts = obj.object_name.split('/')

                # Support both formats:
                # 1. display_id/images/filename.jpg (original format)
                # 2. display_id/filename.jpg (simplified format)
                if len(parts) >= 3 and parts[1] == 'images':
                    # Original format: display_id/images/filename.jpg
                    image_info = {
                        'object_name': obj.object_name,
                        'url': f"{self.minio_endpoint}/{self.bucket_name}/{obj.object_name}",
                        'display_id': parts[0],
                        'filename': parts[2],
                        'size': obj.size,
                        'last_modified': obj.last_modified.isoformat() if obj.last_modified else None
                    }
                    images.append(image_info)
                elif len(parts) == 2:
                    # Simplified format: display_id/filename.jpg
                    image_info = {
                        'object_name': obj.object_name,
                        'url': f"{self.minio_endpoint}/{self.bucket_name}/{obj.object_name}",
                        'display_id': parts[0],
                        'filename': parts[1],
                        'size': obj.size,
                        'last_modified': obj.last_modified.isoformat() if obj.last_modified else None
                    }
                    images.append(image_info)
            
            # Cache the list in Redis (shorter TTL for lists)
            if self.cache_enabled and images:
                try:
                    self.redis.setex(cache_key, 300, json.dumps(images))  # 5 minute TTL for lists
                    logger.debug(f"Cached image list for {display_id or 'all'}")
                except Exception as e:
                    logger.warning(f"Redis cache write error: {e}")
            
            return images
            
        except Exception as e:
            logger.error(f"Error listing display images: {e}")
            return []
    
    def get_image_stream(self, object_name: str) -> Optional[bytes]:
        """
        Get image data from MinIO with Redis caching
        
        Args:
            object_name: Object name in MinIO
            
        Returns:
            Image data as bytes or None
        """
        # Check Redis cache first
        if self.cache_enabled:
            try:
                cache_key = f"image:{object_name}"
                cached_data = self.redis.get(cache_key)
                if cached_data:
                    logger.debug(f"Image cache hit for {object_name}")
                    return cached_data
            except Exception as e:
                logger.warning(f"Redis cache read error: {e}")
        
        # Fetch from MinIO
        try:
            response = self.client.get_object(self.bucket_name, object_name)
            data = response.read()
            response.close()
            response.release_conn()
            
            # Cache in Redis
            if self.cache_enabled and data:
                try:
                    cache_key = f"image:{object_name}"
                    self.redis.setex(cache_key, self.cache_ttl, data)
                    logger.debug(f"Cached image {object_name} in Redis")
                except Exception as e:
                    logger.warning(f"Redis cache write error: {e}")
            
            return data
        except Exception as e:
            logger.error(f"Error getting image stream: {e}")
            return None
    
    def delete_display_image(self, object_name: str) -> bool:
        """
        Delete a display image from MinIO and clear cache
        
        Args:
            object_name: Object name to delete
            
        Returns:
            True if successful
        """
        try:
            # Delete from MinIO
            self.client.remove_object(self.bucket_name, object_name)
            logger.info(f"Deleted display image: {object_name}")
            
            # Clear from Redis cache
            if self.cache_enabled:
                try:
                    cache_key = f"image:{object_name}"
                    self.redis.delete(cache_key)
                    
                    # Also clear list cache for the display
                    display_id = object_name.split('/')[0] if '/' in object_name else None
                    if display_id:
                        self.redis.delete(f"image_list:{display_id}")
                    self.redis.delete(f"image_list:all")
                    
                    logger.debug(f"Cleared cache for {object_name}")
                except Exception as e:
                    logger.warning(f"Redis cache delete error: {e}")
            
            return True
        except Exception as e:
            logger.error(f"Error deleting display image: {e}")
            return False