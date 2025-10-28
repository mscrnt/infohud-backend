import os
import json
import redis
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import logging
from display_config import DEFAULT_DISPLAY_CONFIG, merge_configs, validate_config
from models import DisplayDatabase

logger = logging.getLogger(__name__)

class DisplayStore:
    """Redis-backed storage for display management"""
    
    def __init__(self):
        # Redis connection
        redis_host = os.getenv('REDIS_HOST', 'localhost')
        redis_port = int(os.getenv('REDIS_PORT', 6379))
        
        try:
            self.redis = redis.Redis(
                host=redis_host,
                port=redis_port,
                decode_responses=True,
                socket_connect_timeout=5
            )
            # Test connection
            self.redis.ping()
            logger.info(f"Connected to Redis at {redis_host}:{redis_port}")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            # Fallback to memory storage
            self.redis = None
            self._memory_store = {}
        
        # SQLite for persistent storage
        self.db = DisplayDatabase()
    
    def register_display(self, display_id: str, display_info: Dict[str, Any]) -> bool:
        """Register or update a display"""
        try:
            # Save to SQLite first (persistent)
            self.db.save_display(
                display_id, 
                display_info.get('name', f'Display {display_id}'),
                display_info.get('resolution', '400x600'),
                display_info.get('orientation', 'portrait')
            )
            
            # Add registration timestamp
            display_info['registered_at'] = datetime.now().isoformat()
            display_info['last_seen'] = datetime.now().isoformat()
            
            if self.redis:
                # Store display info
                self.redis.hset(f"display:{display_id}", mapping={
                    k: json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                    for k, v in display_info.items()
                })
                
                # Add to active displays set with expiry
                self.redis.zadd("active_displays", {display_id: datetime.now().timestamp()})
                
                # Set display configuration with defaults
                config = self.get_display_config(display_id)
                if not config:
                    self.set_display_config(display_id, DEFAULT_DISPLAY_CONFIG)
                
                # Set display state
                state = self.redis.hgetall(f"display_state:{display_id}")
                if not state:
                    self.redis.hset(f"display_state:{display_id}", mapping={
                        'current_content': DEFAULT_DISPLAY_CONFIG['content_sequence'][0],
                        'last_rotation': datetime.now().isoformat()
                    })
                
                # Set expiry for automatic cleanup (10 minutes)
                self.redis.expire(f"display:{display_id}", 600)
                self.redis.expire(f"display_state:{display_id}", 600)
                
                return True
            else:
                # Memory fallback
                self._memory_store[f"display:{display_id}"] = display_info
                return True
                
        except Exception as e:
            logger.error(f"Error registering display: {e}")
            return False
    
    def get_display(self, display_id: str) -> Optional[Dict[str, Any]]:
        """Get display information"""
        try:
            if self.redis:
                data = self.redis.hgetall(f"display:{display_id}")
                if data:
                    # Parse JSON fields
                    for key in data:
                        try:
                            data[key] = json.loads(data[key])
                        except:
                            pass  # Keep as string if not JSON
                    return data
            else:
                return self._memory_store.get(f"display:{display_id}")
        except Exception as e:
            logger.error(f"Error getting display: {e}")
            return None
    
    def update_last_seen(self, display_id: str):
        """Update display last seen timestamp"""
        try:
            if self.redis:
                self.redis.hset(f"display:{display_id}", "last_seen", datetime.now().isoformat())
                self.redis.zadd("active_displays", {display_id: datetime.now().timestamp()})
                # Refresh expiry
                self.redis.expire(f"display:{display_id}", 600)
                self.redis.expire(f"display_state:{display_id}", 600)
            else:
                if f"display:{display_id}" in self._memory_store:
                    self._memory_store[f"display:{display_id}"]['last_seen'] = datetime.now().isoformat()
        except Exception as e:
            logger.error(f"Error updating last seen: {e}")
    
    def get_all_displays(self) -> List[Dict[str, Any]]:
        """Get all active displays"""
        try:
            displays = []
            
            if self.redis:
                # Get active displays from sorted set
                active_ids = self.redis.zrange("active_displays", 0, -1)
                
                for display_id in active_ids:
                    display = self.get_display(display_id)
                    if display:
                        display['id'] = display_id
                        # Get current state
                        state = self.get_display_state(display_id)
                        if state:
                            display['current_content'] = state.get('current_content', 'unknown')
                        displays.append(display)
                
                # Clean up stale displays
                cutoff = (datetime.now() - timedelta(minutes=10)).timestamp()
                self.redis.zremrangebyscore("active_displays", 0, cutoff)
            else:
                # Memory fallback
                for key, value in self._memory_store.items():
                    if key.startswith("display:"):
                        display_id = key.split(":", 1)[1]
                        display = value.copy()
                        display['id'] = display_id
                        displays.append(display)
            
            return displays
        except Exception as e:
            logger.error(f"Error getting all displays: {e}")
            return []
    
    def get_display_state(self, display_id: str) -> Optional[Dict[str, Any]]:
        """Get display state and settings"""
        try:
            if self.redis:
                state = self.redis.hgetall(f"display_state:{display_id}")
                if state:
                    # Parse JSON fields
                    json_fields = ['content_sequence', 'header_info']
                    for field in json_fields:
                        if field in state and isinstance(state[field], str):
                            try:
                                state[field] = json.loads(state[field])
                            except:
                                if field == 'content_sequence':
                                    state[field] = ['weather', 'stocks', 'news', 'images']
                                else:
                                    state[field] = {}
                    return state
            else:
                return self._memory_store.get(f"display_state:{display_id}")
        except Exception as e:
            logger.error(f"Error getting display state: {e}")
            return None
    
    def set_display_state(self, display_id: str, state_updates: Dict[str, Any]):
        """Update display state"""
        try:
            if self.redis:
                # Convert lists/dicts to JSON
                updates = {}
                for key, value in state_updates.items():
                    if isinstance(value, (list, dict)):
                        updates[key] = json.dumps(value)
                    else:
                        updates[key] = str(value)
                
                self.redis.hset(f"display_state:{display_id}", mapping=updates)
                
                # Header info should persist longer (1 hour) since it's updated less frequently
                if 'header_info' in state_updates:
                    self.redis.expire(f"display_state:{display_id}", 3600)
                else:
                    self.redis.expire(f"display_state:{display_id}", 600)
            else:
                if f"display_state:{display_id}" not in self._memory_store:
                    self._memory_store[f"display_state:{display_id}"] = {}
                self._memory_store[f"display_state:{display_id}"].update(state_updates)
        except Exception as e:
            logger.error(f"Error setting display state: {e}")
    
    def set_display_content(self, display_id: str, content_type: str):
        """Set current content type for a display"""
        self.set_display_state(display_id, {
            'current_content': content_type,
            'last_rotation': datetime.now().isoformat(),
            'manual_override': 'true'
        })
    
    def get_next_content(self, display_id: str) -> str:
        """Get next content type in rotation"""
        state = self.get_display_state(display_id)
        if not state:
            return 'weather'
        
        # Check if rotation is enabled
        if state.get('rotation_enabled', 'true') == 'false':
            return state.get('current_content', 'weather')
        
        # Get content sequence
        sequence = state.get('content_sequence', ['weather', 'stocks', 'news', 'images'])
        if isinstance(sequence, str):
            try:
                sequence = json.loads(sequence)
            except:
                sequence = ['weather', 'stocks', 'news', 'images']
        
        current = state.get('current_content', 'weather')
        
        # Find next in sequence
        try:
            current_idx = sequence.index(current)
            next_idx = (current_idx + 1) % len(sequence)
            return sequence[next_idx]
        except ValueError:
            return sequence[0] if sequence else 'weather'
    
    def add_command(self, display_id: str, command: Dict[str, Any]):
        """Add a command to display's queue"""
        try:
            if self.redis:
                command['timestamp'] = datetime.now().isoformat()
                self.redis.lpush(f"commands:{display_id}", json.dumps(command))
                # Keep only last 10 commands
                self.redis.ltrim(f"commands:{display_id}", 0, 9)
                self.redis.expire(f"commands:{display_id}", 600)
            else:
                # Memory fallback
                key = f"commands:{display_id}"
                if key not in self._memory_store:
                    self._memory_store[key] = []
                self._memory_store[key].insert(0, command)
                self._memory_store[key] = self._memory_store[key][:10]
        except Exception as e:
            logger.error(f"Error adding command: {e}")
    
    def get_commands(self, display_id: str) -> List[Dict[str, Any]]:
        """Get pending commands for a display"""
        try:
            if self.redis:
                # Get all commands and clear the list
                commands = []
                while True:
                    cmd = self.redis.rpop(f"commands:{display_id}")
                    if not cmd:
                        break
                    try:
                        commands.append(json.loads(cmd))
                    except:
                        pass
                return commands
            else:
                # Memory fallback
                key = f"commands:{display_id}"
                commands = self._memory_store.get(key, [])
                self._memory_store[key] = []
                return commands
        except Exception as e:
            logger.error(f"Error getting commands: {e}")
            return []
    
    def get_display_count(self) -> int:
        """Get count of active displays"""
        try:
            if self.redis:
                return self.redis.zcard("active_displays")
            else:
                # Count displays in memory store
                count = 0
                for key in self._memory_store:
                    if key.startswith("display:"):
                        count += 1
                return count
        except Exception as e:
            logger.error(f"Error getting display count: {e}")
            return 0
    
    def get_display_config(self, display_id: str) -> Optional[Dict[str, Any]]:
        """Get display configuration"""
        try:
            # Try Redis first (cache)
            if self.redis:
                config_str = self.redis.get(f"config:{display_id}")
                if config_str:
                    return json.loads(config_str)
            
            # Fall back to SQLite
            config = self.db.get_config(display_id)
            if config:
                # Cache in Redis for next time
                if self.redis:
                    self.redis.set(f"config:{display_id}", json.dumps(config))
                    self.redis.expire(f"config:{display_id}", 600)
                return config
            
            # Memory store fallback
            if not self.redis:
                return self._memory_store.get(f"config:{display_id}")
            
            return None
        except Exception as e:
            logger.error(f"Error getting display config: {e}")
            return None
    
    def set_display_config(self, display_id: str, config: Dict[str, Any]):
        """Set display configuration"""
        try:
            # Validate configuration
            is_valid, errors = validate_config(config)
            if not is_valid:
                logger.error(f"Invalid configuration: {errors}")
                return False
            
            # Save to SQLite (persistent)
            if not self.db.save_config(display_id, config):
                return False
            
            # Update Redis cache
            if self.redis:
                self.redis.set(f"config:{display_id}", json.dumps(config))
                self.redis.expire(f"config:{display_id}", 600)
            else:
                self._memory_store[f"config:{display_id}"] = config
            
            # Log configuration change
            self.db.log_event(display_id, 'config_updated', {'config': config})
            
            # Update content sequence in state
            self.set_display_state(display_id, {
                'content_sequence': config.get('content_sequence', ['weather', 'stocks', 'news', 'images'])
            })
            
            return True
        except Exception as e:
            logger.error(f"Error setting display config: {e}")
            return False
    
    def update_display_config(self, display_id: str, updates: Dict[str, Any]):
        """Update specific parts of display configuration"""
        try:
            # Get current config
            current = self.get_display_config(display_id) or DEFAULT_DISPLAY_CONFIG.copy()
            
            # Merge updates
            updated_config = merge_configs(current, updates)
            
            # Save updated config
            return self.set_display_config(display_id, updated_config)
        except Exception as e:
            logger.error(f"Error updating display config: {e}")
            return False