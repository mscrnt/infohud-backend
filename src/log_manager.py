import os
import json
import requests
from datetime import datetime
from typing import List, Dict, Any
import logging
from minio import Minio
from minio.error import S3Error
import io
import threading
import time

class LogManager:
    def __init__(self):
        # MinIO configuration
        self.minio_endpoint = '192.168.69.197:9000'
        self.minio_access_key = 'firelog'
        self.minio_secret_key = 'fire_p@ssword1'
        self.bucket_name = 'infohud-logs'
        
        # Initialize MinIO client
        self.client = Minio(
            self.minio_endpoint,
            access_key=self.minio_access_key,
            secret_key=self.minio_secret_key,
            secure=False
        )
        
        # Setup logging
        self.logger = logging.getLogger('log_manager')
        
        # Ensure bucket exists
        try:
            if not self.client.bucket_exists(self.bucket_name):
                self.client.make_bucket(self.bucket_name)
                self.logger.info(f"Created bucket: {self.bucket_name}")
        except S3Error as e:
            self.logger.error(f"Error checking/creating bucket: {e}")
        
        # Local cache for batching
        self.log_cache = {}
        self.cache_size = 100  # Batch size before upload
        self.cache_time = {}  # Track when each display's cache was last uploaded
        self.max_cache_time = 300  # Maximum time (5 minutes) before forcing upload
        
        # Start background thread for periodic uploads
        self.upload_thread = threading.Thread(target=self._periodic_upload_worker, daemon=True)
        self.upload_thread.start()
    
    def store_logs(self, display_id: str, logs: List[Dict[str, Any]]) -> bool:
        """
        Store logs from a display device
        
        Args:
            display_id: Unique display identifier
            logs: List of log entries
            
        Returns:
            bool: Success status
        """
        try:
            # Add display_id and timestamp to each log
            processed_logs = []
            for log in logs:
                log['display_id'] = display_id
                log['received_at'] = datetime.now().isoformat()
                processed_logs.append(log)
            
            # Add to cache
            if display_id not in self.log_cache:
                self.log_cache[display_id] = []
                self.cache_time[display_id] = time.time()
            
            self.log_cache[display_id].extend(processed_logs)
            
            # Check if we should upload (size or time based)
            should_upload = (
                len(self.log_cache[display_id]) >= self.cache_size or
                (time.time() - self.cache_time.get(display_id, time.time())) > self.max_cache_time
            )
            
            if should_upload:
                return self._upload_logs(display_id)
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error storing logs: {e}")
            return False
    
    def _upload_logs(self, display_id: str) -> bool:
        """
        Upload cached logs to MinIO
        
        Args:
            display_id: Display identifier
            
        Returns:
            bool: Success status
        """
        try:
            if display_id not in self.log_cache or not self.log_cache[display_id]:
                return True
            
            # Prepare logs for upload
            logs_to_upload = self.log_cache[display_id]
            self.log_cache[display_id] = []  # Clear cache
            
            # Create object name with timestamp (organized by display/date/time)
            now = datetime.now()
            object_name = f"{display_id}/{now.strftime('%Y/%m/%d')}/logs_{now.strftime('%H%M%S')}.json"
            
            # Convert to JSON
            log_data = {
                'display_id': display_id,
                'upload_time': now.isoformat(),
                'log_count': len(logs_to_upload),
                'logs': logs_to_upload
            }
            data = json.dumps(log_data, indent=2)
            
            # Upload to MinIO
            data_stream = io.BytesIO(data.encode('utf-8'))
            self.client.put_object(
                self.bucket_name,
                object_name,
                data_stream,
                length=len(data),
                content_type='application/json'
            )
            
            self.logger.info(f"Uploaded {len(logs_to_upload)} logs for {display_id} to {object_name}")
            self.cache_time[display_id] = time.time()  # Reset cache time
            return True
                
        except Exception as e:
            # Put logs back in cache on failure
            if display_id in self.log_cache:
                self.log_cache[display_id] = logs_to_upload + self.log_cache.get(display_id, [])
            self.logger.error(f"Error uploading logs: {e}")
            return False
    
    def flush_all_logs(self):
        """Force upload all cached logs"""
        for display_id in list(self.log_cache.keys()):
            self._upload_logs(display_id)
    
    def get_log_stats(self) -> Dict[str, Any]:
        """Get statistics about cached logs"""
        stats = {}
        for display_id, logs in self.log_cache.items():
            stats[display_id] = {
                'cached_count': len(logs),
                'oldest': logs[0]['received_at'] if logs else None,
                'newest': logs[-1]['received_at'] if logs else None,
                'last_upload': datetime.fromtimestamp(self.cache_time.get(display_id, 0)).isoformat()
            }
        return stats
    
    def _periodic_upload_worker(self):
        """Background worker to periodically check and upload old logs"""
        while True:
            try:
                time.sleep(60)  # Check every minute
                
                # Check each display's cache age
                current_time = time.time()
                for display_id in list(self.log_cache.keys()):
                    if display_id in self.cache_time:
                        cache_age = current_time - self.cache_time[display_id]
                        if cache_age > self.max_cache_time and self.log_cache[display_id]:
                            self.logger.info(f"Periodic upload for {display_id} (age: {cache_age:.1f}s)")
                            self._upload_logs(display_id)
                            
            except Exception as e:
                self.logger.error(f"Error in periodic upload worker: {e}")
                time.sleep(5)