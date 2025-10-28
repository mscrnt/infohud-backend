"""
MQTT Manager for InfoHUD Backend
Handles all MQTT communication with display clients
"""

import os
import json
import logging
import threading
import time
from datetime import datetime
import paho.mqtt.client as mqtt
from typing import Dict, List, Callable, Optional

logger = logging.getLogger(__name__)

class MQTTManager:
    def __init__(self, display_store):
        self.display_store = display_store
        self.client = None
        self.connected = False
        self.subscriptions = {}
        self.client_handlers = {}
        self.enabled = os.getenv('MQTT_ENABLED', 'false').lower() == 'true'

        # MQTT Configuration
        self.host = os.getenv('MQTT_HOST', '192.168.69.11')
        self.port = int(os.getenv('MQTT_PORT', 1883))
        self.username = os.getenv('MQTT_USERNAME', 'teslamate')
        self.password = os.getenv('MQTT_PASSWORD', '123qwe')

        # Topic prefixes
        self.topic_prefix = "infohud"

        # Initialize MQTT client only if enabled
        if self.enabled:
            self._setup_mqtt_client()
        else:
            logger.info("MQTT is disabled (set MQTT_ENABLED=true to enable)")
        
    def _setup_mqtt_client(self):
        """Setup MQTT client with callbacks"""
        # Use a unique client ID with hostname and timestamp to avoid conflicts
        import socket
        hostname = socket.gethostname()
        client_id = f"infohud-backend-{hostname}-{int(time.time())}"

        # Create client with explicit MQTT 3.1.1 protocol
        self.client = mqtt.Client(
            client_id=client_id,
            protocol=mqtt.MQTTv311,  # Explicitly use MQTT 3.1.1
            clean_session=True
        )

        # Set credentials
        if self.username and self.password:
            self.client.username_pw_set(self.username, self.password)

        # Set callbacks
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        logger.info(f"MQTT client initialized with ID: {client_id}")
        
        # Start connection in a separate thread
        threading.Thread(target=self._connect_loop, daemon=True).start()
    
    def _connect_loop(self):
        """Maintain MQTT connection with auto-reconnect"""
        reconnect_delay = 5
        while True:
            try:
                if not self.connected:
                    logger.info(f"Attempting MQTT connection to {self.host}:{self.port} (username: {self.username})")
                    self.client.connect(self.host, self.port, 60)
                    self.client.loop_forever()
                    # If loop_forever() exits, wait before reconnecting
                    logger.info(f"MQTT loop exited, reconnecting in {reconnect_delay}s...")
                    time.sleep(reconnect_delay)
            except Exception as e:
                logger.error(f"MQTT connection error: {e}")
                logger.debug(f"MQTT config: host={self.host}, port={self.port}, username={self.username}")
                time.sleep(reconnect_delay)  # Wait before retry
    
    def _on_connect(self, client, userdata, flags, rc):
        """Callback for successful connection"""
        error_messages = {
            0: "Connection successful",
            1: "Connection refused - incorrect protocol version",
            2: "Connection refused - invalid client identifier",
            3: "Connection refused - server unavailable",
            4: "Connection refused - bad username or password",
            5: "Connection refused - not authorized"
        }

        if rc == 0:
            self.connected = True
            logger.info(f"✓ Connected to MQTT broker at {self.host}:{self.port}")

            # Subscribe to client topics
            self._subscribe_to_topics()
        else:
            error_msg = error_messages.get(rc, f"Unknown error code: {rc}")
            logger.error(f"✗ Failed to connect to MQTT broker: {error_msg} (code {rc})")
    
    def _on_disconnect(self, client, userdata, rc):
        """Callback for disconnection"""
        was_connected = self.connected
        self.connected = False

        # Only log unexpected disconnections (rc != 0 means abnormal disconnect)
        if rc != 0 and was_connected:
            error_messages = {
                1: "Incorrect protocol version",
                2: "Invalid client identifier",
                3: "Server unavailable",
                4: "Bad username or password",
                5: "Not authorized",
                7: "Connection lost (network error)"
            }
            error_msg = error_messages.get(rc, f"Unknown error code: {rc}")
            logger.warning(f"Lost connection to MQTT broker: {error_msg} (code {rc})")
    
    def _on_message(self, client, userdata, msg):
        """Handle incoming MQTT messages"""
        try:
            topic = msg.topic
            payload = json.loads(msg.payload.decode('utf-8'))
            
            logger.debug(f"Received message on {topic}: {payload}")
            
            # Route message based on topic
            if topic.endswith('/announce'):
                self._handle_client_announce(payload)
            elif '/status' in topic:
                self._handle_client_status(topic, payload)
            elif '/response' in topic:
                self._handle_command_response(topic, payload)
            elif '/logs' in topic:
                self._handle_client_logs(topic, payload)
                
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON in message: {msg.payload}")
        except Exception as e:
            logger.error(f"Error handling MQTT message: {e}")
    
    def _subscribe_to_topics(self):
        """Subscribe to all necessary topics"""
        topics = [
            f"{self.topic_prefix}/clients/announce",
            f"{self.topic_prefix}/clients/+/status",
            f"{self.topic_prefix}/clients/+/response",
            f"{self.topic_prefix}/clients/+/logs"
        ]
        
        for topic in topics:
            self.client.subscribe(topic)
            logger.info(f"Subscribed to {topic}")
    
    def _handle_client_announce(self, payload):
        """Handle new client announcements"""
        client_id = payload.get('client_id')
        display_name = payload.get('display_name', 'Unknown Display')
        capabilities = payload.get('capabilities', {})
        
        logger.info(f"New client announced: {client_id} - {display_name}")
        
        # Register the client if not already registered
        if not self.display_store.get_display(client_id):
            # Auto-register the client
            display_info = {
                'name': display_name,
                'resolution': capabilities.get('resolution', '400x600'),
                'display_type': capabilities.get('display_type', 'waveshare_4in0e'),
                'capabilities': capabilities,
                'mqtt_enabled': True,
                'ip': 'mqtt-client'  # Since we don't have IP over MQTT
            }
            self.display_store.register_display(client_id, display_info)
        
        # Send welcome message with configuration
        self.send_client_config(client_id)
    
    def _handle_client_status(self, topic, payload):
        """Handle client status updates"""
        # Extract client_id from topic
        parts = topic.split('/')
        client_id = parts[-2]  # infohud/clients/{client_id}/status
        
        # Update display state with status
        status_data = {
            'last_heartbeat': datetime.now().isoformat(),
            'cpu_usage': payload.get('cpu_usage'),
            'memory_usage': payload.get('memory_usage'),
            'disk_usage': payload.get('disk_usage'),
            'display_health': payload.get('display_health', 'unknown'),
            'uptime': payload.get('uptime'),
            'ip_address': payload.get('ip_address'),
            'mqtt_connected': True
        }
        
        self.display_store.set_display_state(client_id, status_data)
        logger.debug(f"Updated status for client {client_id}")
    
    def _handle_command_response(self, topic, payload):
        """Handle command responses from clients"""
        parts = topic.split('/')
        client_id = parts[-2]
        
        command_id = payload.get('command_id')
        status = payload.get('status')
        result = payload.get('result')
        error = payload.get('error')
        
        logger.info(f"Command response from {client_id}: {command_id} - {status}")
        
        # Store command response
        response_data = {
            f'command_response_{command_id}': {
                'status': status,
                'result': result,
                'error': error,
                'timestamp': datetime.now().isoformat()
            }
        }
        self.display_store.set_display_state(client_id, response_data)
    
    def _handle_client_logs(self, topic, payload):
        """Handle log messages from clients"""
        parts = topic.split('/')
        client_id = parts[-2]
        
        log_entry = {
            'timestamp': payload.get('timestamp', datetime.now().isoformat()),
            'level': payload.get('level', 'INFO'),
            'message': payload.get('message', ''),
            'source': 'client'
        }
        
        # Store in display state (could also forward to logging system)
        logger.info(f"[{client_id}] {log_entry['level']}: {log_entry['message']}")
    
    def send_command(self, client_id: str, command: dict) -> str:
        """Send a command to a specific client"""
        if not self.connected:
            raise Exception("MQTT not connected")
        
        # Add command ID and timestamp
        command['command_id'] = f"cmd_{int(time.time() * 1000)}"
        command['timestamp'] = datetime.now().isoformat()
        
        topic = f"{self.topic_prefix}/clients/{client_id}/command"
        payload = json.dumps(command)
        
        self.client.publish(topic, payload)
        logger.info(f"Sent command to {client_id}: {command['type']}")
        
        return command['command_id']
    
    def broadcast_command(self, command: dict):
        """Broadcast a command to all clients"""
        if not self.connected:
            raise Exception("MQTT not connected")
        
        command['timestamp'] = datetime.now().isoformat()
        
        topic = f"{self.topic_prefix}/global/commands"
        payload = json.dumps(command)
        
        self.client.publish(topic, payload)
        logger.info(f"Broadcast command: {command['type']}")
    
    def send_client_config(self, client_id: str):
        """Send configuration to a client"""
        config = self.display_store.get_display_config(client_id)
        if not config:
            config = self.display_store.get_default_config()
        
        command = {
            'type': 'config_update',
            'config': config
        }
        
        self.send_command(client_id, command)
    
    def push_code_update(self, version: str, download_url: str, checksum: str):
        """Push code update notification to all clients"""
        command = {
            'type': 'code_update',
            'version': version,
            'url': download_url,
            'checksum': checksum
        }
        
        self.broadcast_command(command)
    
    def restart_client(self, client_id: str):
        """Restart a specific client"""
        command = {
            'type': 'control',
            'action': 'restart'
        }
        
        return self.send_command(client_id, command)
    
    def reboot_client(self, client_id: str):
        """Reboot a specific client device"""
        command = {
            'type': 'control',
            'action': 'reboot'
        }
        
        return self.send_command(client_id, command)
    
    def clear_client_cache(self, client_id: str):
        """Clear cache on a specific client"""
        command = {
            'type': 'control',
            'action': 'clear_cache'
        }
        
        return self.send_command(client_id, command)
    
    def get_connection_status(self) -> dict:
        """Get MQTT connection status"""
        return {
            'connected': self.connected,
            'broker': f"{self.host}:{self.port}",
            'client_id': self.client._client_id.decode() if self.client else None
        }