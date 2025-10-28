#!/usr/bin/env python3
"""
Test MQTT Communication
Quick test to verify MQTT connectivity and client management
"""

import os
import time
import json
import paho.mqtt.client as mqtt
from datetime import datetime

# MQTT Configuration
MQTT_HOST = os.getenv('MQTT_HOST', '192.168.69.11')
MQTT_PORT = int(os.getenv('MQTT_PORT', 1883))
MQTT_USER = os.getenv('MQTT_USERNAME', 'teslamate')
MQTT_PASS = os.getenv('MQTT_PASSWORD', '123qwe')

class MQTTTester:
    def __init__(self):
        # Use unique client ID to avoid conflicts
        import socket
        hostname = socket.gethostname()
        self.client = mqtt.Client(client_id=f"infohud-test-{hostname}-{int(time.time())}")
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.connected = False
        
    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"✓ Connected to MQTT broker at {MQTT_HOST}:{MQTT_PORT}")
            self.connected = True
            
            # Subscribe to topics
            topics = [
                "infohud/clients/announce",
                "infohud/clients/+/status",
                "infohud/clients/+/response",
                "infohud/clients/+/logs"
            ]
            
            for topic in topics:
                client.subscribe(topic)
                print(f"  Subscribed to: {topic}")
        else:
            print(f"✗ Failed to connect: {rc}")
    
    def on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode('utf-8'))
            timestamp = datetime.now().strftime("%H:%M:%S")
            
            print(f"\n[{timestamp}] Message on {msg.topic}")
            
            # Parse topic
            parts = msg.topic.split('/')
            
            if msg.topic.endswith('/announce'):
                print(f"  → New client announced: {payload.get('client_id')}")
                print(f"    Name: {payload.get('display_name')}")
                
            elif '/status' in msg.topic:
                client_id = parts[-2]
                print(f"  → Status from {client_id}")
                print(f"    CPU: {payload.get('cpu_usage', 'N/A')}%")
                print(f"    Memory: {payload.get('memory_usage', 'N/A')}%")
                print(f"    IP: {payload.get('ip_address', 'N/A')}")
                
            elif '/logs' in msg.topic:
                client_id = parts[-2]
                print(f"  → Log from {client_id}")
                print(f"    [{payload.get('level')}] {payload.get('message')}")
                
            elif '/response' in msg.topic:
                client_id = parts[-2]
                print(f"  → Response from {client_id}")
                print(f"    Command: {payload.get('command_id')}")
                print(f"    Status: {payload.get('status')}")
                
        except json.JSONDecodeError:
            print(f"  ✗ Invalid JSON: {msg.payload}")
        except Exception as e:
            print(f"  ✗ Error: {e}")
    
    def test_connection(self):
        """Test MQTT connection"""
        print(f"\n=== Testing MQTT Connection ===")
        print(f"Broker: {MQTT_HOST}:{MQTT_PORT}")
        print(f"User: {MQTT_USER}")
        
        # Set credentials
        self.client.username_pw_set(MQTT_USER, MQTT_PASS)
        
        # Connect
        try:
            self.client.connect(MQTT_HOST, MQTT_PORT, 60)
            self.client.loop_start()
            
            # Wait for connection
            timeout = 5
            while not self.connected and timeout > 0:
                time.sleep(1)
                timeout -= 1
            
            if self.connected:
                print("\n✓ MQTT connection successful!")
                return True
            else:
                print("\n✗ MQTT connection failed!")
                return False
                
        except Exception as e:
            print(f"\n✗ Connection error: {e}")
            return False
    
    def test_commands(self, client_id: str):
        """Test sending commands to a client"""
        print(f"\n=== Testing Commands for {client_id} ===")
        
        # Test restart command
        command = {
            'type': 'control',
            'action': 'restart',
            'command_id': f'test-{int(time.time())}',
            'timestamp': datetime.now().isoformat()
        }
        
        topic = f"infohud/clients/{client_id}/command"
        print(f"Sending restart command to {topic}")
        
        self.client.publish(topic, json.dumps(command))
        print("✓ Command sent")
        
        # Wait for response
        print("Waiting for response...")
        time.sleep(5)
    
    def monitor(self, duration: int = 30):
        """Monitor MQTT traffic"""
        print(f"\n=== Monitoring MQTT Traffic ({duration}s) ===")
        print("Listening for client activity...\n")
        
        time.sleep(duration)
    
    def run(self):
        """Run all tests"""
        # Test connection
        if not self.test_connection():
            return
        
        # Monitor for a bit to see clients
        self.monitor(10)
        
        # If you know a client ID, test commands
        # client_id = "your-client-id-here"
        # self.test_commands(client_id)
        
        print("\n=== Test Complete ===")
        self.client.loop_stop()
        self.client.disconnect()

if __name__ == "__main__":
    tester = MQTTTester()
    tester.run()